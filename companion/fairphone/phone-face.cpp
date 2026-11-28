// Foreground Qt Quick adapter for the existing Pip face core. No direct KMS.
#include "face.hpp"
#include "camera-bridge.hpp"
#include "feedback-bridge.hpp"
#include <QPropertyAnimation>
#include <QParallelAnimationGroup>
#include <QAccelerometer>
#include <QDateTime>
#include <QDesktopServices>
#include <QJsonArray>
#include <QUrl>
#include <QFile>
#include <QGuiApplication>
#include <QImage>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLightSensor>
#include <QMouseEvent>
#include <QMutex>
#include <QMutexLocker>
#include <QPainter>
#include <QQuickPaintedItem>
#include <QQuickWindow>
#include <QScreen>
#include <QSocketNotifier>
#include <QTimer>
#include <QTouchEvent>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <deque>
#include <functional>
#include <iostream>
#include <sstream>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

using namespace companion;
static double mono() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
static double epoch() { return QDateTime::currentMSecsSinceEpoch()/1000.; }
static double clamp(double x, double lo, double hi) { return std::max(lo,std::min(hi,x)); }
static void sample(std::deque<double>& values, double x) {
    values.push_back(x);
    if (values.size()>4096) values.pop_front();
}
static double percentile(const std::deque<double>& values, double q) {
    if (values.empty()) return 0;
    std::vector<double> sorted(values.begin(),values.end());
    std::sort(sorted.begin(),sorted.end());
    return sorted[size_t((sorted.size()-1)*q)];
}
struct Metrics {
    QMutex mutex;
    uint64_t frames=0, slow=0, physical=0, control=0;
    double first=0, last=0;
    std::deque<double> render, intervals, touchLatency, controlLatency;
    std::vector<std::pair<double,bool>> pending, rendered;
    void swapped() {
        QMutexLocker lock(&mutex);
        double t=mono();
        if (!frames) first=t;
        else { sample(intervals,(t-last)*1000); if(t-last>.025) ++slow; }
        last=t; ++frames;
        for (auto entry:rendered) sample(entry.second?touchLatency:controlLatency,(t-entry.first)*1000);
        rendered.clear();
    }
    void input(bool isPhysical) {
        QMutexLocker lock(&mutex);
        ++(isPhysical?physical:control);
        if(pending.size()<256) pending.emplace_back(mono(),isPhysical);
    }
    void painted() {
        QMutexLocker lock(&mutex);
        rendered.insert(rendered.end(),pending.begin(),pending.end()); pending.clear();
    }
    void reset() {
        QMutexLocker lock(&mutex);
        frames=slow=physical=control=0; first=last=0;
        render.clear(); intervals.clear(); touchLatency.clear(); controlLatency.clear();
        pending.clear(); rendered.clear();
    }
    QJsonObject json() {
        QMutexLocker lock(&mutex);
        return {{"frames",double(frames)},{"fps",frames>1?(frames-1)/(last-first):0},
            {"intervals_over_25ms",double(slow)},
            {"frame_ms_p50",percentile(intervals,.5)},{"frame_ms_p95",percentile(intervals,.95)},
            {"frame_ms_p99",percentile(intervals,.99)},
            {"cpu_render_ms_p50",percentile(render,.5)},{"cpu_render_ms_p95",percentile(render,.95)},
            {"physical_input_events",double(physical)},{"control_input_events",double(control)},
            {"physical_latency_samples",int(touchLatency.size())},
            {"qt_input_to_swap_ms_p95",percentile(touchLatency,.95)},
            {"control_latency_samples",int(controlLatency.size())},
            {"control_to_swap_ms_p95",percentile(controlLatency,.95)},
            {"timing_boundary","Qt event receipt to frameSwapped; compositor/display latency excluded"}};
    }
};

class Datagram {
public:
    int fd=-1;
    std::string path;
    explicit Datagram(const std::string& local={}) : path(local) {
        fd=socket(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
        if(fd<0) throw std::runtime_error("socket failed");
        if(!path.empty()) {
            auto a=address(path);
            if(bind(fd,reinterpret_cast<sockaddr*>(&a),sizeof(a))<0) {
                close(fd); fd=-1; throw std::runtime_error("bind failed: "+path);
            }
            chmod(path.c_str(),0600);
        }
    }
    ~Datagram(){ if(fd>=0) close(fd); if(!path.empty()) unlink(path.c_str()); }
    static sockaddr_un address(const std::string& destination) {
        sockaddr_un a{}; a.sun_family=AF_UNIX;
        if(destination.size()>=sizeof(a.sun_path)) throw std::runtime_error("socket path too long");
        std::strcpy(a.sun_path,destination.c_str()); return a;
    }
    bool send(const std::string& destination,const QJsonObject& message) {
        auto a=address(destination); auto bytes=QJsonDocument(message).toJson(QJsonDocument::Compact);
        return sendto(fd,bytes.data(),bytes.size(),MSG_NOSIGNAL,reinterpret_cast<sockaddr*>(&a),sizeof(a))==bytes.size();
    }
};

class FaceItem : public QQuickPaintedItem {
public:
    Face face;
    Metrics metrics;
    std::function<void(const FaceEvent&)> notify;
    std::function<void(bool)> purr;
    double glossUntil=0;bool petting=false;
    explicit FaceItem(QQuickItem* parent):QQuickPaintedItem(parent) {
        setWidth(Width); setHeight(Height); setTransformOrigin(QQuickItem::TopLeft);
        setTextureSize(QSize(Width,Height)); setOpaquePainting(true); setFillColor(Qt::black);
        face.idle(mono()); previous=mono();
    }
    void paint(QPainter* painter) override {
        painter->drawImage(QPoint(0,0),image);
        metrics.painted();
    }
    void advance() {
        double start=mono(); face.update(start,clamp(start-previous,0,.1)); previous=start;
        for(const auto& e:face.takeEvents()) if(notify) notify(e);
        auto pose=face.pose();
        float gloss=float(clamp((glossUntil-start)/.25,0,1));
        if(gloss>0&&!face.touching)for(auto& eye:pose.eyes){eye.width*=1+.08f*gloss;eye.height*=1+.12f*gloss;}
        renderer.draw(pose,face.gazeX,face.gazeY,start,pixels,true,gloss);
        image=QImage(reinterpret_cast<const uchar*>(pixels.data()),Width,Height,Width*4,QImage::Format_RGB32);
        { QMutexLocker lock(&metrics.mutex); sample(metrics.render,(mono()-start)*1000); }
        update();
    }
    void touch(bool down,float x,float y,bool physical) {
        auto previous=face.pets;
        face.touch(down,x,y,mono(),physical); metrics.input(physical);
        if(physical){
            if(face.pets>previous)petting=true;
            if(purr&&petting)purr(down);
            if(!down)petting=false;
        }
        // Update gesture state for every sample; render once per display frame.
        // Avoid rasterizing at the touchscreen's higher sample rate.
    }
private:
    Renderer renderer;
    std::vector<uint32_t> pixels;
    QImage image;
    double previous=0;
};

class VoiceHud : public QQuickPaintedItem {
public:
    QString state="starting",message="Waking up";
    bool cameraMode=false;
    QJsonArray sources;
    explicit VoiceHud(QQuickItem* parent):QQuickPaintedItem(parent) {
        setWidth(Width);setHeight(210);setTransformOrigin(QQuickItem::TopLeft);
        setTextureSize(QSize(Width,210));setVisible(false);
    }
    void paint(QPainter* p) override {
        p->setRenderHint(QPainter::Antialiasing);
        p->setPen(QPen(QColor("#63e5eb"),1.5));
        p->setBrush(QColor(state=="listening"?"#124249":"#092025"));
        p->drawRoundedRect(QRectF(90,8,300,54),24,24);
        p->setPen(QColor("#b5f6f7"));QFont font=p->font();font.setPixelSize(19);p->setFont(font);
        if(cameraMode){p->drawText(QRectF(0,8,65,54),Qt::AlignCenter,"×");p->drawText(QRectF(415,8,65,54),Qt::AlignCenter,"Flip");}
        p->drawText(QRectF(90,8,300,54),Qt::AlignCenter,cameraMode?(state=="listening"?"Pause mic":state=="paused"?"Resume mic":"Interrupt"):state=="disabled"?"Speech is resting":state=="listening"?"Release to send":"Hold to talk");
        font.setPixelSize(14);p->setFont(font);p->setPen(QColor("#88abb0"));
        if(state!="idle"||message!="Hold to talk")p->drawText(QRectF(12,72,456,25),Qt::AlignCenter,message);
        drawSources(p);
    }
    void sourceLinks(QJsonArray next){sources=next;update();}
    void drawSources(QPainter* p) {
        QFont font=p->font();font.setPixelSize(12);p->setFont(font);p->setPen(QColor("#63e5eb"));
        for(int i=0;i<sources.size();++i){auto source=sources[i].toObject();
            QString label=QString::number(i+1)+". "+(source["read"].toBool()?"[page] ":"[snippet] ")+source["title"].toString();
            label=p->fontMetrics().elidedText(label,Qt::ElideRight,450);
            p->drawText(QRectF(15,108+i*23,450,22),Qt::AlignLeft|Qt::AlignVCenter,label);
        }
    }
    void setState(QString next,QString text){state=next;message=text;update();}
};

class ThoughtBubble : public QQuickPaintedItem {
public:
    QString query,phase,answer;QJsonArray sources;
    explicit ThoughtBubble(QQuickItem* parent):QQuickPaintedItem(parent){setWidth(480);setHeight(410);setTransformOrigin(QQuickItem::TopLeft);setTextureSize(QSize(480,410));setVisible(false);}
    void paint(QPainter* p) override {
        p->setRenderHint(QPainter::Antialiasing);p->setPen(QPen(QColor("#587f83"),1.2));p->setBrush(QColor("#0a1d22"));
        p->drawRoundedRect(QRectF(1,1,478,355),25,25);p->drawEllipse(QPointF(270,373),10,10);p->drawEllipse(QPointF(288,397),6,6);
        QFont font=p->font();font.setPixelSize(18);p->setFont(font);p->setPen(QColor("#effffb"));
        p->drawText(QRectF(22,18,420,65),Qt::TextWordWrap,query);
        p->drawText(QRectF(442,7,28,28),Qt::AlignCenter,"×");
        font.setPixelSize(13);p->setFont(font);p->setPen(QColor("#9fbabc"));p->drawText(QRectF(23,89,430,24),phase);
        p->setPen(QColor("#b6f4ee"));
        for(int i=0;i<sources.size();++i){auto source=sources[i].toObject();
            QString text=QString(source["read"].toBool()?"Read · ":"Result · ")+source["title"].toString();
            p->drawText(QRectF(23,124+i*32,434,29),Qt::AlignVCenter,p->fontMetrics().elidedText(text,Qt::ElideRight,430));}
        font.setPixelSize(15);p->setFont(font);p->setPen(QColor("#effffb"));
        p->drawText(QRectF(23,263,432,74),Qt::TextWordWrap,answer);
    }
};

class FeedbackPanel : public QQuickPaintedItem {
public:
    PhoneFeedback* feedback=nullptr;bool expanded=false;
    explicit FeedbackPanel(QQuickItem* parent):QQuickPaintedItem(parent){setWidth(170);setHeight(180);setTransformOrigin(QQuickItem::TopLeft);setTextureSize(QSize(170,180));}
    void paint(QPainter* p) override {
        if(!feedback)return;
        auto state=feedback->status();p->setRenderHint(QPainter::Antialiasing);
        p->setBrush(QColor("#092025"));p->setPen(QPen(QColor("#426166"),1));
        p->drawRoundedRect(QRectF(1,1,168,expanded?176:32),12,12);
        QFont font=p->font();font.setPixelSize(12);p->setFont(font);p->setPen(QColor("#b4d4d4"));
        p->drawText(QRectF(9,2,154,28),Qt::AlignCenter,!state["available"].toBool()?"Purr unavailable":state["feedbackEnabled"].toBool()?"Purr · on  ▾":"Purr · off  ▾");
        if(expanded){QStringList labels=state["mode"].toString()=="breathing"?QStringList{"Off","On · tuned purr","Original purr"}:QStringList{"Off","Soft","Medium","Firm"};for(int i=0;i<labels.size();++i)p->drawText(QRectF(13,37+i*34,144,30),Qt::AlignVCenter,labels[i]);}
    }
    bool press(QPointF point){
        if(!QRectF(0,0,170,expanded?180:34).contains(point))return false;
        if(point.y()<34)expanded=!expanded;
        else{int index=int((point.y()-37)/34);if(feedback->status()["mode"].toString()=="breathing"){
            if(index==2)feedback->original();else if(index==0||index==1)feedback->configure(index==1,feedback->status()["strength"].toDouble(.2));
        }else if(index>=0&&index<4){double values[]={.2,.2,.32,.45};feedback->configure(index>0,values[index]);}expanded=false;}
        update();return true;
    }
};

class PhoneWindow : public QQuickWindow {
public:
    FaceItem* item;VoiceHud* hud;ThoughtBubble* bubble;FeedbackPanel* feedbackPanel;
    bool voiceEnabled=false,voiceContact=false,cameraMode=false,cameraButton=false;
    CameraBridge* camera=nullptr;PhoneFeedback* feedback=nullptr;
    std::function<void(const char*)> voiceEvent;
    int touchId=-1;QPointF lastPoint;
    QParallelAnimationGroup* movement=nullptr;
    QString searchTurn,searchPhase;quint64 transitionGeneration=0;
    double transitionUntil=0;
    PhoneWindow() {
        setTitle("Pip");setColor(QColor(3,5,8));
        item=new FaceItem(contentItem());item->setZ(2);
        hud=new VoiceHud(contentItem());hud->setZ(3);
        bubble=new ThoughtBubble(contentItem());bubble->setZ(4);
        feedbackPanel=new FeedbackPanel(contentItem());feedbackPanel->setZ(5);
        connect(this,&QQuickWindow::widthChanged,this,[this]{layout();});
        connect(this,&QQuickWindow::heightChanged,this,[this]{layout();});
        connect(this,&QQuickWindow::frameSwapped,this,[this]{item->metrics.swapped();},Qt::DirectConnection);
        connect(this,&QWindow::activeChanged,this,[this]{
            if(feedback)feedback->foreground(isActive()&&isExposed());
            if(!isActive()&&voiceEvent){
                dismissSearch();voiceEvent("background");voiceContact=false;
                if(touchId>=0&&!cameraButton)contact(false,lastPoint);
                touchId=-1;cameraButton=false;
            }
        });
    }
    void layout(){
        double reserved=voiceEnabled?110:0;
        double scale=std::min(width()/double(Width),height()/double(Height+reserved));
        item->setScale(scale);item->setX((width()-Width*scale)/2);item->setY((height()-reserved*scale-Height*scale)/2);
        if(!searchTurn.isEmpty())item->setY(height()*.76-Height*scale*.49);
        if(cameraMode){double small=width()/double(Width)*.34;item->setScale(small);item->setX(16);item->setY(height()-reserved*scale-Height*small-12);}
        if(camera)camera->layout(width(),height()-reserved*scale);
        hud->setVisible(voiceEnabled);hud->setScale(scale);hud->setX((width()-Width*scale)/2);hud->setY(height()-reserved*scale);
        double bubbleScale=width()/480.*.86;bubble->setScale(bubbleScale);bubble->setX(width()*.07);bubble->setY(std::max(60.,height()*.12));
        feedbackPanel->setScale(scale*.72);feedbackPanel->setX(width()-170*scale*.72-16);feedbackPanel->setY(54);
    }
    void animateLayout(int duration,int delay=0){
        if(movement){movement->stop();movement->deleteLater();movement=nullptr;}
        double oldX=item->x(),oldY=item->y(),oldScale=item->scale();layout();
        double target[]={item->x(),item->y(),item->scale()};item->setX(oldX);item->setY(oldY);item->setScale(oldScale);
        auto generation=++transitionGeneration;transitionUntil=mono()+(duration+delay)/1000.;
        QTimer::singleShot(delay,this,[this,generation,duration,oldX,oldY,oldScale,target0=target[0],target1=target[1],target2=target[2]]{
            if(generation!=transitionGeneration)return;
            movement=new QParallelAnimationGroup(this);
            const char* names[]={"x","y","scale"};double previous[]={oldX,oldY,oldScale};double targets[]={target0,target1,target2};
            for(int i=0;i<3;++i){auto* animation=new QPropertyAnimation(item,names[i],movement);animation->setDuration(duration);animation->setStartValue(previous[i]);animation->setEndValue(targets[i]);animation->setEasingCurve(QEasingCurve::InOutCubic);movement->addAnimation(animation);}
            movement->start();
        });
    }
    void dismissSearch(){
        if(searchTurn.isEmpty())return;
        searchTurn.clear();searchPhase.clear();
        auto* fade=new QPropertyAnimation(bubble,"opacity",this);fade->setDuration(220);fade->setEndValue(0);fade->start(QAbstractAnimation::DeleteWhenStopped);
        QTimer::singleShot(225,this,[this]{if(searchTurn.isEmpty())bubble->setVisible(false);});
        animateLayout(300);
    }
    bool present(QJsonObject value){
        QString operation=value["operation"].toString(),turn=value["turn_id"].toString();
        if(turn.isEmpty()||turn.size()>64)throw std::runtime_error("Invalid presentation turn");
        if(operation=="search"){
            if(cameraMode)return false;
            searchTurn=turn;searchPhase="searching";bubble->query=value["query"].toString().left(256);
            bubble->answer.clear();bubble->sources=QJsonArray();hud->sources=QJsonArray();hud->update();
            bubble->setVisible(true);bubble->setOpacity(0);
            auto* fade=new QPropertyAnimation(bubble,"opacity",this);fade->setDuration(300);fade->setEndValue(1);fade->start(QAbstractAnimation::DeleteWhenStopped);
            animateLayout(300);
        }else if(turn!=searchTurn)return false;
        else if(operation=="dismiss"){dismissSearch();return true;}
        else if(operation!="update"&&operation!="complete")throw std::runtime_error("Invalid presentation operation");
        if(value.contains("phase"))searchPhase=value["phase"].toString().left(40);
        bubble->phase=searchPhase;
        if(value.contains("sources")){auto sources=value["sources"].toArray();if(sources.size()>4)throw std::runtime_error("Too many bubble sources");bubble->sources=sources;}
        if(value.contains("answer"))bubble->answer=value["answer"].toString().left(220);
        bubble->update();
        if(operation=="complete")QTimer::singleShot(4000,this,[this,turn]{if(searchTurn==turn)dismissSearch();});
        return true;
    }
    void cameraLayout(bool enabled){
        dismissSearch();cameraMode=enabled;hud->cameraMode=enabled;hud->update();
        if(enabled){item->glossUntil=mono()+.25;if(!item->face.touching)item->face.setExpression("surprised",mono(),.35);animateLayout(350,150);}
        else animateLayout(350);
    }
    QJsonObject presentation() const{return {{"mode",cameraMode?"camera":searchTurn.isEmpty()?"face":"search"},{"turn_id",searchTurn},{"phase",searchPhase},{"transitioning",mono()<transitionUntil}};}
    void contact(bool down,QPointF point){
        lastPoint=point;QPointF local=item->mapFromScene(point);
        item->touch(down,clamp(local.x(),0,Width-1),clamp(local.y(),0,Height-1),true);
    }
protected:
    bool event(QEvent* e) override {
        if(e->type()==QEvent::Expose&&feedback){
            feedback->foreground(isActive()&&isExposed());
            if(!isExposed()&&voiceEvent)voiceEvent("background");
        }
        if(e->type()==QEvent::TouchBegin||e->type()==QEvent::TouchUpdate||e->type()==QEvent::TouchEnd){
            auto* touch=static_cast<QTouchEvent*>(e);
            for(const auto& point:touch->touchPoints()){
                if(touchId<0&&point.state()==Qt::TouchPointPressed)touchId=point.id();
                if(point.id()!=touchId)continue;
                bool down=point.state()!=Qt::TouchPointReleased;
                if(point.state()==Qt::TouchPointPressed){
                    if(feedbackPanel->press(feedbackPanel->mapFromScene(point.pos())))cameraButton=true;
                    if(!cameraButton&&bubble->isVisible()&&!searchTurn.isEmpty()){
                        auto position=bubble->mapFromScene(point.pos());
                        if(QRectF(0,0,480,355).contains(position)){
                            cameraButton=true;
                            if(position.x()>430&&position.y()<45){if(voiceEvent)voiceEvent("presentation_dismiss");dismissSearch();}
                            else if(position.y()>=124&&position.y()<252){int index=int((position.y()-124)/32);
                                if(index<bubble->sources.size())QDesktopServices::openUrl(QUrl(bubble->sources[index].toObject()["url"].toString()));}
                        }
                    }
                    if(!cameraButton&&cameraMode){auto position=hud->mapFromScene(point.pos());cameraButton=position.y()>=0;
                        if(cameraButton&&voiceEvent)voiceEvent(position.x()<70?"session_close":position.x()>410?"camera_switch":"microphone");
                        else{auto local=item->mapFromScene(point.pos());cameraButton=!QRectF(0,0,Width,Height).contains(local);}}
                }
                if(cameraButton){if(!down){touchId=-1;cameraButton=false;}e->accept();return true;}
                if(point.state()==Qt::TouchPointPressed&&voiceEnabled){auto position=hud->mapFromScene(point.pos());voiceContact=QRectF(70,0,340,75).contains(position);
                    if(voiceContact&&hud->state!="disabled"){dismissSearch();hud->setState("listening","Listening");if(voiceEvent)voiceEvent("begin");}}
                if(voiceContact){if(!down){if(hud->state!="disabled"){hud->setState("transcribing","Finding the words");if(voiceEvent)voiceEvent("end");}voiceContact=false;}}
                else contact(down,point.pos());
                if(!down)touchId=-1;
                break;
            }
            e->accept();return true;
        }
        if(e->type()==QEvent::TouchCancel){
            if(touchId>=0){if(voiceContact){if(voiceEvent)voiceEvent("background");voiceContact=false;}else contact(false,lastPoint);touchId=-1;cameraButton=false;}
            if(feedback)feedback->release();
            e->accept();return true;
        }
        return QQuickWindow::event(e);
    }
};

class Sensors : public QObject {
public:
    QAccelerometer acceleration;
    QLightSensor light;
    bool enabled=false;
    uint64_t accelerometerSamples=0,lightSamples=0,sent=0,failed=0;
    QJsonObject latest;
    double lastMotion=0,lastLight=0,lastSample=0,peak=0,jerkPeak=0,previousStrength=0;
    double gx=0,gy=0,gz=0;bool gravityReady=false;
    bool hapticWindow=false;
    QTimer health;
    std::function<bool()> ownVibration;
    Datagram& channel;
    std::string mind;
    Sensors(Datagram& socket,std::string destination):channel(socket),mind(std::move(destination)) {
        acceleration.setDataRate(20);
        connect(&acceleration,&QAccelerometer::readingChanged,this,[this]{
            auto* r=acceleration.reading(); if(!r) return;
            ++accelerometerSamples;
            hapticWindow=hapticWindow||(ownVibration&&ownVibration());
            double x=r->x(),y=r->y(),z=r->z(),now=mono();
            latest["accelerometer"]=QJsonObject{{"x",x},{"y",y},{"z",z}};
            if(!gravityReady){gx=x;gy=y;gz=z;gravityReady=true;}
            double dt=lastSample?clamp(now-lastSample,.01,.5):.05;lastSample=now;
            gx+=.08*(x-gx);gy+=.08*(y-gy);gz+=.08*(z-gz);
            double strength=std::max(std::abs(std::sqrt(x*x+y*y+z*z)-9.80665),std::sqrt((x-gx)*(x-gx)+(y-gy)*(y-gy)+(z-gz)*(z-gz)))/9.80665;
            peak=std::max(peak,strength);jerkPeak=std::max(jerkPeak,std::abs(strength-previousStrength)/dt);previousStrength=strength;
            if(now-lastMotion<.2)return;
            lastMotion=now;
            observation("fp4.accelerometer","motion",QJsonObject{{"x",clamp(gx/9.80665,-1,1)},
                {"y",clamp(gy/9.80665,-1,1)},{"strength",clamp(strength,0,1)}},true,
                QJsonObject{{"peak",clamp(peak,0,4)},{"jerk",clamp(jerkPeak,0,100)},{"self_haptic",hapticWindow}});
            peak=0;jerkPeak=0;hapticWindow=false;
        });
        connect(&light,&QLightSensor::readingChanged,this,[this]{
            auto* r=light.reading(); if(!r) return; ++lightSamples;
            double lux=std::max(0.,r->lux()); latest["light_lux"]=lux;
            if(mono()-lastLight<.2) return;
            lastLight=mono();
            observation("fp4.light","light",clamp(std::log1p(lux)/std::log1p(1000.),0,1));
        });
        connect(&health,&QTimer::timeout,this,[this]{
            if(!enabled)return;
            bool connected=light.isActive()&&light.isConnectedToBackend();
            if(latest.contains("light_lux"))observation("fp4.light","light",clamp(std::log1p(latest["light_lux"].toDouble())/std::log1p(1000.),0,1),connected,QJsonObject(),true);
            if(mono()-lastSample>3)observation("fp4.accelerometer","motion",QJsonValue(),false);
        });health.start(2000);
    }
    void observation(const char* source,const char* kind,QJsonValue value,bool connected=true,QJsonObject features=QJsonObject(),bool cached=false) {
        QJsonObject reading{{"source",source},{"kind",kind},{"at",epoch()},{"confidence",.8},
            {"value",value},{"simulated",false},{"connected",connected},{"features",features},{"cached",cached},
            {"delivery",QString(kind)=="light"?"on_change":"periodic"}};
        if(channel.send(mind,{{"command","observe"},{"observation",reading}})) ++sent; else ++failed;
    }
    void start(bool on) {
        enabled=on;
        if(on) { acceleration.start(); light.start(); }
        else { acceleration.stop(); light.stop();
            observation("fp4.accelerometer","motion",QJsonValue(),false);
            observation("fp4.light","light",QJsonValue(),false); }
    }
    QJsonObject status() const {
        return {{"enabled",enabled},{"accelerometer_connected",acceleration.isConnectedToBackend()},
            {"light_connected",light.isConnectedToBackend()},
            {"accelerometer_samples",double(accelerometerSamples)},{"light_samples",double(lightSamples)},
            {"observations_sent",double(sent)},{"send_failures",double(failed)}, {"latest",latest},
            {"calibration","raw peak/jerk at 20Hz; gravity-filtered tilt; change-only light with backend health; learned baselines in mind"}};
    }
};

int main(int argc,char** argv) {
    QGuiApplication::setAttribute(Qt::AA_UseOpenGLES);
    QGuiApplication::setAttribute(Qt::AA_SynthesizeMouseForUnhandledTouchEvents,false);
    QGuiApplication app(argc,argv);
    app.setApplicationName("pip-phone-probe");
    std::string root="/tmp/pip-phone-suite";QString feedbackSettings;
    double duration=120;
    bool showcase=false,voiceEnabled=false;
    for(int i=1;i<argc;++i) {
        std::string a=argv[i];
        if(a.rfind("--runtime=",0)==0) root=a.substr(10);
        else if(a.rfind("--duration=",0)==0) duration=std::stod(a.substr(11));
        else if(a=="--showcase") showcase=true;
        else if(a.rfind("--settings=",0)==0)feedbackSettings=QString::fromStdString(a.substr(11));
        else if(a=="--voice") voiceEnabled=true;
    }
    try {
        Datagram controls(root+"/face.sock"), events;
        Sensors sensors(events,root+"/mind.sock");
        PhoneWindow window;
        window.voiceEnabled=voiceEnabled;
        window.feedback=new PhoneFeedback(feedbackSettings,&window);window.feedbackPanel->feedback=window.feedback;
        window.item->purr=[&window](bool down){if(down)window.feedback->purr();else window.feedback->release();};
        sensors.ownVibration=[&window]{return window.feedback->active();};
        window.feedback->powerChanged=[&](QJsonValue online){events.send(root+"/mind.sock",{{"command","power"},{"online",online}});};
        window.feedback->refreshPower();
        window.camera=new CameraBridge(QString::fromStdString(root),window.contentItem());
        window.camera->notify=[&](QJsonObject event){events.send(root+"/voice.sock",event);};
        window.voiceEvent=[&](const char* command){events.send(root+"/voice.sock",{{"command",command}});};
        Clip greeting;
        greeting.load((QCoreApplication::applicationDirPath()+"/hello.faceclip").toStdString());
        window.item->notify=[&](const FaceEvent& event){
            events.send(root+"/mind.sock",{{"event",QString::fromStdString(event.kind)},
                {"duration",event.duration},{"x",event.x},{"y",event.y},{"travel",event.travel},
                {"source",event.physical?"qt-touch":"control"}});
        };
        auto status=[&] {
            auto state=QJsonDocument::fromJson(QByteArray::fromStdString("{"+window.item->face.status(mono())+"}")).object();
            state["ok"]=true; state["backend"]="qtquick"; state["metrics"]=window.item->metrics.json();
            state["camera"]=window.camera->status();state["haptics"]=window.feedback->status();state["presentation"]=window.presentation();
            state["sensors"]=sensors.status(); state["logical_width"]=window.width(); state["logical_height"]=window.height();
            state["render_width"]=Width; state["render_height"]=Height;
            state["visible"]=window.isVisible()&&window.isExposed();state["active"]=window.isActive();
            state["voice_enabled"]=voiceEnabled;state["voice_state"]=window.hud->state;
            state["display_reported_refresh_hz"]=window.screen()?window.screen()->refreshRate():0;
            return state;
        };
        QSocketNotifier notifier(controls.fd,QSocketNotifier::Read);
        QObject::connect(&notifier,&QSocketNotifier::activated,&app,[&](int){
            for(int limit=0;limit<32;++limit) {
                char buffer[16384]; sockaddr_un peer{}; socklen_t size=sizeof(peer);
                ssize_t n=recvfrom(controls.fd,buffer,sizeof(buffer),0,reinterpret_cast<sockaddr*>(&peer),&size);
                if(n<0) break;
                QJsonObject reply;
                try {
                    std::istringstream input(std::string(buffer,size_t(n)));
                    std::string command,name; input>>command;
                    auto t=mono(); bool redraw=false;
                    if(command=="status") reply=status();
                    else if(command=="metrics") { input>>name; if(name!="reset") throw std::runtime_error("metrics reset required"); window.item->metrics.reset(); reply={{"ok",true}}; }
                    else if(command=="sensors") { input>>name; if(name!="on"&&name!="off") throw std::runtime_error("on/off required"); sensors.start(name=="on"); reply={{"ok",true}}; }
                    else if(command=="camera") {
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        QString operation=value["operation"].toString();
                        if(operation=="stop"){window.cameraLayout(false);QTimer::singleShot(0,&window,[&window]{window.camera->stop();});}
                        else if(operation=="start"){
                            QString session=value["session_id"].toString(),facing=value["facing"].toString();int gen=value["camera_generation"].toInt(-1);
                            if(session.isEmpty()||session.size()>64||gen<0||gen>1000000||(facing!="rear"&&facing!="front"))throw std::runtime_error("Invalid camera start");
                            window.cameraLayout(true);QTimer::singleShot(0,&window,[&window,session,gen,facing]{window.camera->start(session,gen,facing);});
                        } else if(operation=="capture"){
                            QString id=value["frame_id"].toString();
                            if(id.isEmpty()||id.size()>64||id.contains(QRegExp("[^a-zA-Z0-9_-]")))throw std::runtime_error("Invalid frame id");
                            QTimer::singleShot(0,&window,[&window,id]{try{window.camera->capture(id);}catch(const std::exception& e){auto state=window.camera->status();window.camera->failed(state["generation"].toInt(),e.what());}});
                        } else throw std::runtime_error("Invalid camera operation");
                        reply={{"ok",true}};
                    }
                    else if(command=="presentation") {
                        std::string payload;std::getline(input,payload);QJsonParseError error;
                        auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload),&error);
                        if(error.error!=QJsonParseError::NoError||!value.isObject())throw std::runtime_error("Invalid presentation JSON");
                        reply={{"ok",true},{"accepted",window.present(value.object())}};
                    }
                    else if(command=="haptics"){
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        QString operation=value["operation"].toString();
                        if(operation=="configure"){
                            double strength=value["strength"].toDouble(-1);if(!value["enabled"].isBool()||strength<.05||strength>.5)throw std::runtime_error("Invalid haptic settings");
                            window.feedback->configure(value["enabled"].toBool(),strength);window.feedbackPanel->update();
                        }else if(operation=="preview"){
                            if(value.contains("pulse_ms")||value.contains("interval_ms")||value.contains("duration_ms")){
                                auto integer=[&value](const char* key,int low,int high){double number=value[key].toDouble(-1);
                                    if(!std::isfinite(number)||number<low||number>high||number!=std::floor(number))throw std::runtime_error("Invalid bounded haptic pattern");
                                    return int(number);};
                                int pulse=integer("pulse_ms",1,30),interval=integer("interval_ms",40,400),duration=integer("duration_ms",100,1500);
                                window.feedback->preview(pulse,interval,duration);
                            }else if(window.feedback->status()["mode"].toString()!="breathing")window.feedback->purr();
                        }
                        else if(operation=="original"){if(!window.feedback->original())throw std::runtime_error("Could not restore original purr");window.feedbackPanel->update();}
                        else if(operation=="stop")window.feedback->stop();
                        else if(operation!="status")throw std::runtime_error("Invalid haptic operation");
                        reply=window.feedback->status();reply["ok"]=true;
                    }
                    else if(command=="voice_sources") {
                        std::string payload;std::getline(input,payload);
                        auto sources=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object()["sources"].toArray();
                        if(sources.size()>4)throw std::runtime_error("Too many sources");
                        for(const auto& item:sources){auto source=item.toObject();QUrl url(source["url"].toString());
                            if((url.scheme()!="https"&&url.scheme()!="http")||url.host().isEmpty()||!url.userInfo().isEmpty()||url.toString().size()>2048)throw std::runtime_error("Invalid source URL");}
                        if(window.searchTurn.isEmpty())window.hud->sourceLinks(sources);
                        reply={{"ok",true}};
                    }
                    else if(command=="voice_state") {
                        if(!voiceEnabled)throw std::runtime_error("Voice UI is disabled");
                        std::string payload;std::getline(input,payload);
                        auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        QString state=value["state"].toString(),message=value["message"].toString();
                        const QStringList allowed={"searching","reading","opening","looking","paused","starting","idle","listening","transcribing","thinking","speaking","error","disabled"};
                        if(!allowed.contains(state)||message.size()>80)throw std::runtime_error("Invalid voice state");
                        bool changed=window.hud->state!=state;
                        window.hud->setState(state,message);
                        if(changed&&(state=="listening"||state=="thinking"||state=="speaking"||state=="opening"||state=="looking"||state=="searching"||state=="reading")) {
                            std::string expression=(state=="thinking"||state=="searching"||state=="reading")?"focused":state=="speaking"?"happy":"curious";
                            window.item->face.offer(expression,8,0,state=="listening"?-.12:0,t);
                        }
                        reply={{"ok",true}};
                    } else if(command=="voice_input") {
                        input>>name;if(!voiceEnabled||(name!="begin"&&name!="end"&&name!="cancel"&&name!="session_close"&&name!="camera_switch"&&name!="microphone"&&name!="background"&&name!="presentation_dismiss"))throw std::runtime_error("Invalid voice input");
                        window.voiceEvent(name.c_str());reply={{"ok",true}};
                    }
                    else if(command=="baseline") { input>>name; window.item->face.setBaseline(name,t); reply={{"ok",true}}; redraw=true; }
                    else if(command=="offer") {
                        double seconds=0; float x=0,y=0; input>>name;
                        if(mono()<window.transitionUntil){reply={{"ok",true},{"accepted",false},{"reason","presentation transition"}};}
                        else if(window.cameraMode||!window.searchTurn.isEmpty()||(voiceEnabled&&window.hud->state!="idle"&&window.hud->state!="disabled")){
                            reply={{"ok",true},{"accepted",false},{"reason","explicit interaction"}};
                        }
                        else if(name=="greeting") {
                            if(greeting.keys.empty())throw std::runtime_error("Greeting clip unavailable");
                            reply={{"ok",true},{"accepted",window.item->face.offerGreeting(&greeting,t)}};
                        } else {
                        input>>seconds>>x>>y;
                        if(!input||!std::isfinite(seconds)||!std::isfinite(x)||!std::isfinite(y)||seconds<.1||seconds>8) throw std::runtime_error("invalid offer");
                        reply={{"ok",true},{"accepted",window.item->face.offer(name,seconds,x,y,t)}}; redraw=true;
                        }
                    } else if(command=="expression") {
                        double seconds=5; input>>name>>seconds;
                        if(!input||!std::isfinite(seconds)||seconds<.1||seconds>3600) throw std::runtime_error("invalid expression");
                        window.item->face.setExpression(name,t,seconds); reply={{"ok",true}}; redraw=true;
                    } else if(command=="gaze") {
                        float x=0,y=0; input>>x>>y; if(!input||!std::isfinite(x)||!std::isfinite(y)) throw std::runtime_error("invalid gaze");
                        window.item->face.gaze(x,y,t); reply={{"ok",true}}; redraw=true;
                    } else if(command=="blink"||command=="wink") {window.item->face.blink(t,command=="wink");reply={{"ok",true}};redraw=true;}
                    else if(command=="pet") {window.item->face.pet(t);reply={{"ok",true}};redraw=true;}
                    else if(command=="idle") {window.item->face.idle(t);reply={{"ok",true}};redraw=true;}
                    else if(command=="showcase") {window.item->face.setShowcase(true,t);reply={{"ok",true}};redraw=true;}
                    else if(command=="capture") {
                        if(window.cameraMode||window.camera->status()["open"].toBool())throw std::runtime_error("Window screenshots are unavailable during camera preview");
                        QString path=QString::fromStdString(root+"/pip-window.png");
                        if(!window.grabWindow().save(path))throw std::runtime_error("Window capture failed");
                        reply={{"ok",true},{"path",path}};
                    }
                    else if(command=="touch") {
                        float x=0,y=0;input>>name>>x>>y;
                        if(!input||!std::isfinite(x)||!std::isfinite(y)||(name!="down"&&name!="move"&&name!="up")) throw std::runtime_error("invalid touch");
                        window.item->touch(name!="up",x,y,false);reply={{"ok",true}};
                    } else if(command=="stop") {reply={{"ok",true}};app.quit();}
                    else throw std::runtime_error("unsupported command");
                    if(redraw) window.item->advance();
                } catch(const std::exception& e) {reply={{"ok",false},{"error",e.what()}};}
                auto bytes=QJsonDocument(reply).toJson(QJsonDocument::Compact);
                if(size>sizeof(sa_family_t)) sendto(controls.fd,bytes.data(),bytes.size(),MSG_NOSIGNAL,reinterpret_cast<sockaddr*>(&peer),size);
            }
        });
        QObject::connect(&window,&QQuickWindow::afterAnimating,&app,[&]{window.item->advance();});
        QObject::connect(&window,&QQuickWindow::frameSwapped,&window,[&]{window.update();});
        if(showcase) window.item->face.setShowcase(true,mono());
        window.resize(540,960); window.showFullScreen(); window.layout();window.item->advance();window.update();
        if(duration>0) QTimer::singleShot(int(duration*1000),&app,&QCoreApplication::quit);
        std::cout<<"PIP_PHONE_READY "<<QJsonDocument(status()).toJson(QJsonDocument::Compact).toStdString()<<std::endl;
        int result=app.exec();
        std::cout<<"PIP_PHONE_FINAL "<<QJsonDocument(status()).toJson(QJsonDocument::Compact).toStdString()<<std::endl;
        sensors.start(false); return result;
    } catch(const std::exception& e) {std::cerr<<e.what()<<std::endl;return 1;}
}
