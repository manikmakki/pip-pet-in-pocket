#include <QUuid>
// Foreground Qt Quick adapter for the existing Pip face core. No direct KMS.
#include "face.hpp"
#include "camera-bridge.hpp"
#include "feedback-bridge.hpp"
#include "settings-panel.hpp"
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
#include <QMap>
#include <future>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLightSensor>
#include <QMouseEvent>
#include <QMutex>
#include <QMutexLocker>
#include <QPainter>
#include <QPointer>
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
static double mean(const std::deque<double>& values) {
    double sum=0;for(double value:values)sum+=value;
    return values.empty()?0:sum/values.size();
}
struct Metrics {
    QMutex mutex;
    uint64_t frames=0, slow=0, physical=0, control=0;
    double first=0, last=0;
    std::deque<double> render, intervals, touchLatency, controlLatency;
    std::vector<std::pair<double,bool>> pending, rendered;
    struct VisualTiming {double captured=0,detected=0,received=0;bool valid=false;};
    VisualTiming visualPending,visualPrepared,visualRendered;
    double lastVisualCapture=-1,lastVisualSwap=0,visualSince=0;
    VisualTiming lastVisualTiming;
    uint64_t visualSamples=0;
    std::deque<double> captureDetect,detectSwap,captureSwap;
    void visualInput(double captured,double detected) {
        QMutexLocker lock(&mutex);
        if(captured<visualSince||captured<=lastVisualCapture||!std::isfinite(captured)||!std::isfinite(detected)||
           detected<captured||detected>mono())return;
        lastVisualCapture=captured;visualPending={captured,detected,mono(),true};
    }
    void cancelVisual() {
        QMutexLocker lock(&mutex);visualPending.valid=visualPrepared.valid=visualRendered.valid=false;
    }
    void framePrepared(bool hand) {
        QMutexLocker lock(&mutex);
        if(!hand){visualPending.valid=visualPrepared.valid=visualRendered.valid=false;return;}
        if(visualPending.valid){visualPrepared=visualPending;visualPending.valid=false;}
    }
    QJsonObject trackingUnlocked() const {
        auto stats=[](const std::deque<double>& values){return QJsonObject{{"mean",mean(values)},
            {"p50",percentile(values,.5)},{"p95",percentile(values,.95)}};};
        return {{"samples",double(visualSamples)},{"capture_to_detect_ms",stats(captureDetect)},
            {"detect_to_frame_swapped_ms",stats(detectSwap)},{"capture_to_frame_swapped_ms",stats(captureSwap)},
            {"window_samples",int(captureSwap.size())},{"last_presented_at",lastVisualSwap},
            {"last",visualSamples?QJsonObject{{"capture_to_detect_ms",(lastVisualTiming.detected-lastVisualTiming.captured)*1000},
                {"detect_to_frame_swapped_ms",(lastVisualSwap-lastVisualTiming.detected)*1000},
                {"capture_to_frame_swapped_ms",(lastVisualSwap-lastVisualTiming.captured)*1000}}:QJsonObject()},
            {"boundary","Accepted hand result to prepared face frameSwapped; compositor/panel latency excluded"}};
    }
    QJsonObject tracking(bool reset=false) {
        QMutexLocker lock(&mutex);
        if(reset){captureDetect.clear();detectSwap.clear();captureSwap.clear();visualSamples=0;lastVisualCapture=-1;lastVisualSwap=0;visualSince=mono();
            visualPending.valid=visualPrepared.valid=visualRendered.valid=false;}
        return trackingUnlocked();
    }
    void swapped() {
        QMutexLocker lock(&mutex);
        double t=mono();
        if (!frames) first=t;
        else { sample(intervals,(t-last)*1000); if(t-last>.025) ++slow; }
        last=t; ++frames;
        for (auto entry:rendered) sample(entry.second?touchLatency:controlLatency,(t-entry.first)*1000);
        rendered.clear();
        if(visualRendered.valid){
            sample(captureDetect,(visualRendered.detected-visualRendered.captured)*1000);
            sample(detectSwap,(t-visualRendered.detected)*1000);
            sample(captureSwap,(t-visualRendered.captured)*1000);
            lastVisualSwap=t;lastVisualTiming=visualRendered;++visualSamples;visualRendered.valid=false;
        }
    }
    void input(bool isPhysical) {
        QMutexLocker lock(&mutex);
        ++(isPhysical?physical:control);
        if(pending.size()<256) pending.emplace_back(mono(),isPhysical);
    }
    void painted() {
        QMutexLocker lock(&mutex);
        rendered.insert(rendered.end(),pending.begin(),pending.end()); pending.clear();
        if(visualPrepared.valid){visualRendered=visualPrepared;visualPrepared.valid=false;}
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
            {"tracking",trackingUnlocked()},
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
    std::function<void(double)> vocalPet;
    std::function<void(const QImage&,bool,bool)> presentObjects;
    double glossUntil=0;bool petting=false;
    ActivityVisual activity;
    QString activityId,activityOutcome;
    QJsonObject activityEvent;
    double activityAt=0,activityVx=0,activityVy=0;
    double activitySequence=0;
    double objectUntil=0,objectMotionAge=0;
    bool objectPaused=false;
    bool objectsVisible(double now) const {return now<objectUntil;}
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
        bool lower=false,visible=objectsVisible(start);
        if(visible){
            if(face.activityActive(start)&&!objectPaused)objectMotionAge=std::clamp(start-activityAt,0.,.15);
            auto object=activity;double dt=objectMotionAge;
            lower=object.family=="pebbles"||object.family=="ball";
            object.x=clamp(object.x+activityVx*dt,-.87,.87);
            object.y=lower?clamp(object.y+activityVy*dt,.68,.96):clamp(object.y+activityVy*dt,-.96,-.68);
            object.phaseAge+=dt;
            if((objectPaused||!face.activityActive(start))&&
               (object.phase=="aim"||object.phase=="miss"||object.phase=="cleared"||object.phase=="nudged")){
                object.phase=lower?"observe":"track";object.phaseAge=0;
            }
            objectPixels.assign(Width*Height,0x00030508);
            renderer.drawActivity(object,start,objectPixels);
        }
        if(presentObjects)presentObjects(visible?QImage(reinterpret_cast<const uchar*>(objectPixels.data()),Width,Height,Width*4,QImage::Format_RGB32):QImage(),visible,lower);
        image=QImage(reinterpret_cast<const uchar*>(pixels.data()),Width,Height,Width*4,QImage::Format_RGB32);
        { QMutexLocker lock(&metrics.mutex); sample(metrics.render,(mono()-start)*1000); }
        metrics.framePrepared(face.followingHand(start));
        update();
    }
    void touch(bool down,float x,float y,bool physical) {
        auto previous=face.pets;
        double at=mono();face.touch(down,x,y,at,physical); metrics.input(physical);
        if(physical){
            if(face.pets>previous&&!petting){petting=true;if(vocalPet)vocalPet(at);}
            if(purr&&petting)purr(down);
            if(!down)petting=false;
        }
        // Update gesture state for every sample; render once per display frame.
        // Avoid rasterizing at the touchscreen's higher sample rate.
    }
private:
    Renderer renderer;
    std::vector<uint32_t> pixels;
    std::vector<uint32_t> objectPixels;
    QImage image;
    double previous=0;
};

class ActivityStrip : public QQuickPaintedItem {
    QImage image;
    const int top,stripHeight;
public:
    ActivityStrip(int firstRow,int rows,QQuickItem* parent):QQuickPaintedItem(parent),top(firstRow),stripHeight(rows){
        setWidth(Width);setHeight(rows);setTransformOrigin(QQuickItem::TopLeft);
        setTextureSize(QSize(Width,rows));
        setOpaquePainting(true);setFillColor(QColor(3,5,8));setVisible(false);
    }
    void present(const QImage& frame,bool active){
        setVisible(active);
        if(active){image=frame.copy(0,top,Width,stripHeight);update();}
        else image=QImage();
    }
    void paint(QPainter* painter) override {painter->drawImage(QPoint(0,0),image);}
};

class VoiceHud : public QQuickPaintedItem {
public:
    QString state="starting",message="Waking up";
    bool cameraMode=false,ambient=false;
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

class PhoneWindow : public QQuickWindow {
public:
    FaceItem* item;ActivityStrip* objects;ActivityStrip* upperObjects;VoiceHud* hud;ThoughtBubble* bubble;SettingsPanel* settings;
    QJsonObject detector, visual, acoustic;double detectorAt=0,lastVisualAt=-1,acousticAt=0,lastAcousticEvent=-10;
    quint64 interactionRevision=0;double interactionAt=0;
    bool voiceEnabled=false,voiceContact=false,cameraMode=false,cameraButton=false;
    CameraBridge* camera=nullptr;PhoneFeedback* feedback=nullptr;
    std::function<void(const char*)> voiceEvent;
    int touchId=-1;QPointF lastPoint;
    QParallelAnimationGroup* movement=nullptr;
    QString searchTurn,searchPhase;quint64 transitionGeneration=0;
    double transitionUntil=0;
    explicit PhoneWindow(QString preferences) {
        setTitle("Pip");setColor(QColor(3,5,8));
        item=new FaceItem(contentItem());item->setZ(2);
        objects=new ActivityStrip(215,95,contentItem());objects->setZ(2.5);
        upperObjects=new ActivityStrip(0,120,contentItem());upperObjects->setZ(2.5);
        QPointer<ActivityStrip> objectGuard(objects),upperGuard(upperObjects);
        item->presentObjects=[objectGuard,upperGuard](const QImage& frame,bool visible,bool lower){
            if(objectGuard)objectGuard->present(frame,visible&&lower);
            if(upperGuard)upperGuard->present(frame,visible&&!lower);
        };
        hud=new VoiceHud(contentItem());hud->setZ(3);
        bubble=new ThoughtBubble(contentItem());bubble->setZ(4);
        settings=new SettingsPanel(preferences,contentItem());
        connect(this,&QQuickWindow::widthChanged,this,[this]{layout();});
        connect(this,&QQuickWindow::heightChanged,this,[this]{layout();});
        connect(this,&QQuickWindow::frameSwapped,this,[this]{item->metrics.swapped();},Qt::DirectConnection);
        connect(this,&QWindow::activeChanged,this,[this]{
            if(feedback)feedback->foreground(isActive()&&isExposed());
            if(camera)camera->setForeground(isActive()&&isExposed());
            if(!isActive()){interact();settings->background();layout();}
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
        objects->setScale(scale);objects->setX((width()-Width*scale)/2);
        objects->setY(std::min(height()*.71-45*scale,height()-(reserved+95+12)*scale));
        upperObjects->setScale(scale);upperObjects->setX((width()-Width*scale)/2);
        upperObjects->setY(std::max(12*scale,height()*.27-60*scale));
        if(settings->isOpen()||cameraMode||!searchTurn.isEmpty())item->objectUntil=0;
        if(!searchTurn.isEmpty())item->setY(height()*.76-Height*scale*.49);
        if(settings->isOpen())item->setY(height()*.74-Height*scale*.5);
        if(cameraMode){double small=width()/double(Width)*.34;item->setScale(small);item->setX(16);item->setY(height()-reserved*scale-Height*small-12);}
        if(camera)camera->layout(width(),height()-reserved*scale);
        hud->setVisible(voiceEnabled);hud->setScale(scale);hud->setX((width()-Width*scale)/2);hud->setY(height()-reserved*scale);
        double bubbleScale=width()/480.*.86;bubble->setScale(bubbleScale);bubble->setX(width()*.07);bubble->setY(std::max(60.,height()*.12));
        settings->setWidth(width());settings->setHeight(height());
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
            interact();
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
        interact();
        settings->close();item->face.clearVisual(mono());dismissSearch();cameraMode=enabled;hud->cameraMode=enabled;hud->update();
        if(enabled){item->glossUntil=mono()+.25;if(!item->face.touching)item->face.setExpression("surprised",mono(),.35);animateLayout(350,150);}
        else animateLayout(350);
    }
    QJsonObject presentation() const{return {{"mode",cameraMode?"camera":searchTurn.isEmpty()?"face":"search"},{"turn_id",searchTurn},{"phase",searchPhase},{"transitioning",mono()<transitionUntil}};}
    void contact(bool down,QPointF point){
        lastPoint=point;QPointF local=item->mapFromScene(point);
        item->touch(down,clamp(local.x(),0,Width-1),clamp(local.y(),0,Height-1),true);
    }
    void interact(bool clearObjects=true){++interactionRevision;interactionAt=mono();item->face.clearVisual(interactionAt);item->face.clearActivity(interactionAt);item->metrics.cancelVisual();if(clearObjects)item->objectUntil=0;}
    QJsonObject activityState() const {
        return {{"active",item->face.activityActive(mono())},{"id",item->activityId},
            {"visible",item->objectsVisible(mono())},{"paused",item->objectPaused||!item->face.activityActive(mono())},
            {"phase",QString::fromStdString(item->activity.phase)},{"outcome_id",item->activityOutcome},
            {"family",QString::fromStdString(item->activity.family)},{"event",item->face.activityActive(mono())&&!item->objectPaused?item->activityEvent:QJsonObject()},
            {"at",item->activityAt},{"seq",item->activitySequence}};
    }
    QJsonObject activityOffer(QJsonObject value){
        double t=mono(),at=value["at"].toDouble(-1);
        if(!value["active"].isBool()||!std::isfinite(at)||at<t-.25||at>t+.1||at<item->activityAt)
            throw std::runtime_error("Stale or invalid activity presentation");
        if(value.contains("visible")&&!value["visible"].isBool())throw std::runtime_error("Invalid object visibility");
        bool paused=!value["active"].toBool();
        if(paused&&!value["visible"].toBool()){
            item->face.clearActivity(t);item->objectUntil=0;item->activityAt=at;
            return {{"ok",true},{"accepted",false},{"presented",false}};
        }
        auto id=value["id"].toString(),phase=value["phase"].toString(),outcome=value["outcome_id"].toString();
        auto family=value["family"].toString("firefly");
        double seq=value["seq"].toDouble(-1),age=value["phase_age"].toDouble(-1);
        if(id.isEmpty()||id.size()>56||outcome.size()>64||!std::isfinite(seq)||seq<1||seq>1e12||seq!=std::floor(seq)||
           !std::isfinite(age)||age<0||age>20||!QStringList{"firefly","pebbles","ball"}.contains(family)||
           !QStringList{"discover","track","observe","aim","caught","miss","escaped","cleared","tidied","nudged","settled"}.contains(phase))
            throw std::runtime_error("Invalid activity state");
        auto pair=[&](const char* key){auto list=value[key].toArray();
            if(list.size()!=2)throw std::runtime_error("Invalid activity coordinate");
            for(const auto& coordinate:list)if(!coordinate.isDouble()||!std::isfinite(coordinate.toDouble())||std::abs(coordinate.toDouble())>1)
                throw std::runtime_error("Invalid activity coordinate");
            return list;};
        auto position=pair("position"),velocity=pair("velocity"),gaze=pair("gaze"),aim=pair("aim");
        auto objects=value["objects"].toArray();
        if(objects.size()>5)throw std::runtime_error("Too many virtual objects");
        std::vector<std::array<float,2>> pebbles;
        for(const auto& object:objects){
            auto p=object.toObject()["position"].toArray();
            if(p.size()!=2)throw std::runtime_error("Invalid pebble position");
            for(const auto& v:p)if(!v.isDouble()||!std::isfinite(v.toDouble())||std::abs(v.toDouble())>1)
                throw std::runtime_error("Invalid pebble position");
            pebbles.push_back({float(p[0].toDouble()),float(p[1].toDouble())});
        }
        auto event=value["event"].toObject();
        if(event.isEmpty()&&phase=="caught"&&!outcome.isEmpty())event={{"id",outcome},{"kind","caught"},{"call","playfulness"}};
        if(!event.isEmpty()){
            const QMap<QString,QString> calls={{"discover","curiosity"},{"caught","playfulness"},{"miss","uncertainty"},
                {"tidied","contentment"},{"bounce","surprise"},{"settled","relaxation"}};
            auto eventId=event["id"].toString(),kind=event["kind"].toString();
            if(eventId.isEmpty()||eventId.size()>64||!calls.contains(kind)||calls.value(kind)!=event["call"].toString())
                throw std::runtime_error("Invalid activity event");
        }
        bool current=value["interaction_revision"].toDouble(-1)==double(interactionRevision)&&at>=interactionAt&&
            (id!=item->activityId||seq>item->activitySequence);
        bool allowed=settings->independentEnabled()&&!settings->isOpen()&&isActive()&&isExposed()&&!cameraMode&&
            searchTurn.isEmpty()&&t>=transitionUntil&&(!voiceEnabled||hud->state=="idle"||hud->state=="disabled");
        bool accepted=false,presented=false;
        if(current&&allowed){
            auto expression=phase=="caught"?"happy":phase=="tidied"?"content":phase=="aim"?"focused":
                (phase=="escaped"||phase=="settled")?"content":"curious";
            if(!paused)accepted=item->face.activityAttention(expression,gaze[0].toDouble(),gaze[1].toDouble(),t,.35-(t-at));
            // A paused snapshot may renew an existing world, never start one or
            // acknowledge an action/celebration while physical attention owns Pip.
            presented=accepted||(paused&&id==item->activityId&&event.isEmpty()&&outcome.isEmpty()&&
                (phase=="track"||phase=="observe")&&velocity[0].toDouble()==0&&velocity[1].toDouble()==0);
            if(presented){
                if(paused)item->face.clearActivity(t);
                item->activity={float(position[0].toDouble()),float(position[1].toDouble()),
                    float(aim[0].toDouble()),float(aim[1].toDouble()),age,phase.toStdString(),family.toStdString(),pebbles};
                bool settled=phase=="caught"||phase=="tidied"||phase=="settled"||phase=="escaped";
                item->activityVx=settled?0:velocity[0].toDouble();
                item->activityVy=settled?0:velocity[1].toDouble();
                if(!outcome.isEmpty()&&outcome!=item->activityOutcome&&(phase=="caught"||phase=="miss"||phase=="cleared"||phase=="nudged"))item->face.blink(t);
                item->activityId=id;item->activityOutcome=outcome;item->activityAt=at;item->activitySequence=seq;
                item->activityEvent=event;
                item->objectUntil=std::min(at,t)+.35;item->objectPaused=paused;item->objectMotionAge=0;
            }
        }
        return {{"ok",true},{"accepted",accepted},{"presented",presented},{"id",id},{"seq",seq},
            {"reason",accepted?"accepted":presented?"world paused":!current?"obsolete interaction or sequence":!allowed?"foreground or presentation unavailable":"higher priority face pose"},
            {"gaze",QJsonArray{item->face.gazeX,item->face.gazeY}}};
    }
protected:
    bool event(QEvent* e) override {
        if(e->type()==QEvent::Expose&&feedback){
            feedback->foreground(isActive()&&isExposed());
            if(camera)camera->setForeground(isActive()&&isExposed());
            if(!isExposed()){interact();settings->background();}
            if(!isExposed()&&voiceEvent)voiceEvent("background");
        }
        if(e->type()==QEvent::TouchBegin||e->type()==QEvent::TouchUpdate||e->type()==QEvent::TouchEnd){
            auto* touch=static_cast<QTouchEvent*>(e);
            for(const auto& point:touch->touchPoints()){
                if(touchId<0&&point.state()==Qt::TouchPointPressed)touchId=point.id();
                if(point.id()!=touchId)continue;
                bool down=point.state()!=Qt::TouchPointReleased;
                if(point.state()==Qt::TouchPointPressed){
                    interact(false);
                    bool wasOpen=settings->isOpen();
                    if(settings->press(point.pos())){cameraButton=true;item->face.clearVisual(mono());}
                    if(wasOpen!=settings->isOpen())animateLayout(250);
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
        QString preferences=feedbackSettings.isEmpty()?QString::fromStdString(root)+"/preferences.json":QFileInfo(feedbackSettings).absolutePath()+"/preferences.json";
        PhoneWindow window(preferences);
        window.voiceEnabled=voiceEnabled;
        window.feedback=new PhoneFeedback(feedbackSettings,&window);window.settings->feedback=window.feedback;
        double lastHapticNotice=-10;
        window.item->purr=[&](bool down){
            if(down){
                if(window.settings->acousticEnabled()&&mono()-lastHapticNotice>.1){lastHapticNotice=mono();events.send(root+"/voice.sock",{{"command","acoustic_suppress"},{"until",mono()+.5}});}
                window.feedback->purr();}
            else window.feedback->release();};
        sensors.ownVibration=[&window]{return window.feedback->active();};
        window.feedback->powerChanged=[&](QJsonValue online){events.send(root+"/mind.sock",{{"command","power"},{"online",online}});};
        window.feedback->refreshPower();
        window.camera=new CameraBridge(QString::fromStdString(root),window.contentItem());
        window.settings->cameraState=[&]{return window.camera->passiveStatus();};
        window.settings->detectorState=[&]{return window.detector;};
        auto soundStatus=[&]{
            auto sound=window.acoustic;
            if(mono()-window.acousticAt>2){
                sound["active"]=false;sound["available"]=false;
                sound["reason"]="Sound awareness is unavailable";sound.remove("level");
            }
            return sound;
        };
        window.settings->acousticState=soundStatus;
        window.settings->acousticChanged=[&](bool on){if(!on)events.send(root+"/voice.sock",{{"command","acoustic_suppress"},{"until",mono()+.5}});};
        window.settings->vocalChanged=[&](bool enabled,double volume){events.send(root+"/voice.sock",{{"command","vocal_settings"},{"enabled",enabled},{"volume",volume}});};
        window.settings->independentChanged=[&](bool enabled){if(!enabled)window.interact();};
        window.settings->changed=[&](bool on){window.camera->setPassive(on&&window.detector["available"].toBool());window.item->face.clearVisual(mono());};
        window.camera->notify=[&](QJsonObject event){events.send(root+"/voice.sock",event);};
        window.voiceEvent=[&](const char* command){events.send(root+"/voice.sock",{{"command",command}});};
        quint64 vocalPets=0;double lastVocalPet=0;bool lastVocalSent=false;
        quint64 vocalArrivals=0;
        window.item->vocalPet=[&](double at){
            // Only the first real stroke in a held contact offers an utterance.
            // The nonblocking datagram and short expiry never delay rendering or
            // create a native playback queue; voice owns gain and cooldowns.
            if(!window.settings->vocalEnabled())return;
            ++vocalPets;lastVocalPet=at;
            lastVocalSent=events.send(root+"/voice.sock",{{"command","vocal"},{"call","contentment"},{"source","petting"},
                {"event_id",QString("pet-%1-%2").arg(getpid()).arg(vocalPets)},{"triggered_at",at},{"expires_at",at+.4}});
        };
        Clip greeting;
        greeting.load((QCoreApplication::applicationDirPath()+"/hello.faceclip").toStdString());
        quint64 touchEvents=0;
        const auto touchSession=QUuid::createUuid().toString(QUuid::WithoutBraces);
        window.item->notify=[&](const FaceEvent& event){
            events.send(root+"/mind.sock",{{"event",QString::fromStdString(event.kind)},
                {"event_id",QString("touch-%1-%2").arg(touchSession).arg(++touchEvents)},
                {"duration",event.duration},{"x",event.x},{"y",event.y},{"travel",event.travel},
                {"source",event.physical?"qt-touch":"control"}});
        };
        auto status=[&] {
            auto state=QJsonDocument::fromJson(QByteArray::fromStdString("{"+window.item->face.status(mono())+"}")).object();
            state["ok"]=true; state["backend"]="qtquick"; state["metrics"]=window.item->metrics.json();
            state["camera"]=window.camera->status();state["haptics"]=window.feedback->status();state["presentation"]=window.presentation();
            state["perception"]=window.camera->passiveStatus();state["settings"]=window.settings->status();
            auto visual=window.detector;double frameAt=visual["last_frame_at"].toDouble(-1);
            auto passive=state["perception"].toObject();
            bool known=mono()-window.detectorAt<3 && frameAt>=passive["started_at"].toDouble() && mono()-frameAt<1 &&
                visual["generation"]==passive["generation"] && visual["input_available"].toBool() && visual["available"].toBool() &&
                window.settings->enabled() && passive["active"].toBool() && window.isActive() && window.isExposed();
            visual["available"]=known;visual["at"]=epoch()-std::max(0.,mono()-frameAt);
            visual["attention"]=window.visual["state"];if(!known){visual.remove("faces");visual.remove("hands");}
            state["passive_visual"]=visual;
            state["acoustic"]=soundStatus();
            state["independent"]=window.activityState();
            state["sensors"]=sensors.status(); state["logical_width"]=window.width(); state["logical_height"]=window.height();
            state["render_width"]=Width; state["render_height"]=Height;
            state["visible"]=window.isVisible()&&window.isExposed();state["active"]=window.isActive();
            state["voice_enabled"]=voiceEnabled;state["voice_state"]=window.hud->state;
            state["voice_ambient"]=window.hud->ambient;
            state["vocal_pet"]=QJsonObject{{"offered",double(vocalPets)},{"last_triggered_at",lastVocalPet},{"last_dispatched",lastVocalSent}};
            state["vocal_arrival"]=QJsonObject{{"offered",double(vocalArrivals)}};
            state["interaction_revision"]=double(window.interactionRevision);state["interaction_at"]=window.interactionAt;
            state["display_reported_refresh_hz"]=window.screen()?window.screen()->refreshRate():0;
            return state;
        };
        // Capture pixels on the GUI thread, but encode PNG off-thread just as
        // camera stills are encoded. Large diagnostic screenshots must not
        // starve the body's IPC or trip voice's foreground health watchdog.
        std::future<bool> windowCapture;
        sockaddr_un capturePeer{};socklen_t capturePeerSize=0;QString capturePath;
        QTimer capturePoll;
        QObject::connect(&capturePoll,&QTimer::timeout,&app,[&]{
            if(!windowCapture.valid()||windowCapture.wait_for(std::chrono::seconds(0))!=std::future_status::ready)return;
            bool saved=false;try{saved=windowCapture.get();}catch(const std::exception&){}
            capturePoll.stop();
            QJsonObject result=saved?QJsonObject{{"ok",true},{"path",capturePath}}:
                QJsonObject{{"ok",false},{"error","Window capture failed"}};
            auto bytes=QJsonDocument(result).toJson(QJsonDocument::Compact);
            if(capturePeerSize>sizeof(sa_family_t))sendto(controls.fd,bytes.data(),bytes.size(),MSG_NOSIGNAL,
                reinterpret_cast<sockaddr*>(&capturePeer),capturePeerSize);
        });
        QSocketNotifier notifier(controls.fd,QSocketNotifier::Read);
        QObject::connect(&notifier,&QSocketNotifier::activated,&app,[&](int){
            for(int limit=0;limit<32;++limit) {
                char buffer[16384]; sockaddr_un peer{}; socklen_t size=sizeof(peer);
                ssize_t n=recvfrom(controls.fd,buffer,sizeof(buffer),0,reinterpret_cast<sockaddr*>(&peer),&size);
                if(n<0) break;
                QJsonObject reply;bool deferred=false;
                try {
                    std::istringstream input(std::string(buffer,size_t(n)));
                    std::string command,name; input>>command;
                    auto t=mono(); bool redraw=false;
                    if(command=="status") reply=status();
                    else if(command=="activity") {
                        std::string payload;std::getline(input,payload);QJsonParseError error;
                        auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload),&error);
                        if(error.error!=QJsonParseError::NoError||!value.isObject())throw std::runtime_error("Invalid activity JSON");
                        reply=window.activityOffer(value.object());
                    }
                    else if(command=="tracking") {
                        input>>name;if(name!="status"&&name!="reset")throw std::runtime_error("tracking status/reset required");
                        reply=window.item->metrics.tracking(name=="reset");reply["ok"]=true;
                    }
                    else if(command=="visibility") {
                        input>>name;if(name=="off")window.hide();
                        else if(name=="on"){window.showFullScreen();window.requestActivate();}
                        else throw std::runtime_error("visibility on/off required");
                        reply={{"ok",true}};
                    }
                    else if(command=="settings") {
                        bool wasOpen=window.settings->isOpen();
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        auto operation=value["operation"].toString();
                        if(operation=="configure"){
                            if((value.contains("passive_vision")&&!value["passive_vision"].isBool())||
                               (value.contains("passive_acoustic")&&!value["passive_acoustic"].isBool())||
                               (value.contains("independent_enabled")&&!value["independent_enabled"].isBool())||
                               (value.contains("vocal_enabled")&&!value["vocal_enabled"].isBool()))throw std::runtime_error("Preference toggles must be boolean");
                            if(value.contains("vocal_volume")&&!value["vocal_volume"].isDouble())throw std::runtime_error("Voice volume must be numeric");
                            if(!value["passive_vision"].isBool()&&!value["passive_acoustic"].isBool()&&!value["vocal_enabled"].isBool()&&!value["vocal_volume"].isDouble()&&!value["independent_enabled"].isBool())throw std::runtime_error("A preference value is required");
                            bool vision=value["passive_vision"].isBool()?value["passive_vision"].toBool():window.settings->enabled();
                            bool sound=value["passive_acoustic"].isBool()?value["passive_acoustic"].toBool():window.settings->acousticEnabled();
                            bool vocal=value["vocal_enabled"].isBool()?value["vocal_enabled"].toBool():window.settings->vocalEnabled();
                            double volume=value["vocal_volume"].toDouble(window.settings->vocalGain());
                            if(!std::isfinite(volume)||volume<0||volume>.5)throw std::runtime_error("Voice volume must be between zero and 0.5");
                            bool independent=value["independent_enabled"].isBool()?value["independent_enabled"].toBool():window.settings->independentEnabled();
                            if(!window.settings->configurePreferences(vision,sound,vocal,volume,independent))throw std::runtime_error("Could not save preferences");
                        }else if(operation=="reveal")window.settings->reveal();
                        else if(operation=="open")window.settings->open();
                        else if(operation=="close")window.settings->close();
                        else if(operation=="press"){
                            double x=value["x"].toDouble(-1),y=value["y"].toDouble(-1);
                            if(!std::isfinite(x)||!std::isfinite(y)||x<0||y<0||x>window.width()||y>window.height())throw std::runtime_error("Invalid settings position");
                            window.interact();
                            window.settings->press(QPointF(x,y));
                        }else if(operation!="status")throw std::runtime_error("Invalid settings operation");
                        if(window.settings->isOpen())window.interact();
                        if(wasOpen!=window.settings->isOpen())window.animateLayout(250);
                        reply=window.settings->status();reply["ok"]=true;
                    }
                    else if(command=="acoustic_state") {
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        if(!value["active"].isBool()||!value["available"].isBool())throw std::runtime_error("Invalid acoustic state");
                        window.acoustic={{"active",value["active"]},{"available",value["available"]},{"reason",value["reason"].toString().left(160)}};
                        for(const char* key:{"events","level"}){double v=value[key].toDouble(0);if(!std::isfinite(v)||v<0||v>1e12)throw std::runtime_error("Invalid acoustic metric");window.acoustic[key]=v;}
                        window.acousticAt=t;reply={{"ok",true}};
                    }
                    else if(command=="acoustic_event") {
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        double at=value["at"].toDouble(-1),strength=value["strength"].toDouble(-1);bool accepted=false;
                        if(!std::isfinite(at)||!std::isfinite(strength)||strength<0||strength>1||at>t+.1||at<t-.5)throw std::runtime_error("Stale or invalid acoustic event");
                        if(window.settings->acousticEnabled()&&window.acoustic["active"].toBool()&&t-window.acousticAt<2&&
                           window.isActive()&&window.isExposed()&&!window.settings->isOpen()&&!window.cameraMode&&window.searchTurn.isEmpty()&&
                           !window.feedback->active()&&t-window.lastAcousticEvent>3&&(!voiceEnabled||window.hud->state=="idle")){
                            accepted=window.item->face.offer("curious",.8,window.item->face.gazeX,window.item->face.gazeY,t);
                            if(accepted){window.item->face.tilt(-.04-.05*strength,t,.8);window.item->face.blink(t);window.lastAcousticEvent=t;}
                        }
                        reply={{"ok",true},{"accepted",accepted}};
                    }
                    else if(command=="vision_state") {
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        if(!value["available"].isBool())throw std::runtime_error("Invalid detector availability");
                        window.detector={{"available",value["available"]},{"reason",value["reason"].toString().left(160)}};
                        if(!value["input_available"].isUndefined()&&!value["input_available"].isBool())throw std::runtime_error("Invalid input availability");
                        window.detector["input_available"]=value["input_available"].toBool();
                        for(const char* key:{"faces","hands","inference_ms","capture_to_detect_ms","frames","last_frame_at","generation"}){
                            double number=value[key].toDouble(0);if(!std::isfinite(number)||number<0||number>1e12)throw std::runtime_error("Invalid detector metric");
                            window.detector[key]=number;
                        }
                        window.detectorAt=t;reply={{"ok",true}};
                        window.camera->setPassive(window.settings->enabled()&&value["available"].toBool());
                    }
                    else if(command=="visual_attention") {
                        std::string payload;std::getline(input,payload);auto value=QJsonDocument::fromJson(QByteArray::fromStdString(payload)).object();
                        double at=value["at"].toDouble(-1);
                        if(!value["active"].isBool()||!std::isfinite(at)||at<t-1||at>t+.25)throw std::runtime_error("Stale or invalid visual attention");
                        bool allowed=window.settings->enabled() && window.isActive() && window.isExposed() &&
                            window.camera->passiveStatus()["active"].toBool() && !window.settings->isOpen() && !window.cameraMode && window.searchTurn.isEmpty() &&
                            (!voiceEnabled||window.hud->state=="idle"||window.hud->state=="disabled"||window.hud->ambient);
                        auto passive=window.camera->passiveStatus();
                        bool current=value["generation"]==passive["generation"]&&value["interaction_revision"].toDouble(-1)==double(window.interactionRevision)&&
                            at>=window.interactionAt&&at>=passive["started_at"].toDouble()&&at>=window.lastVisualAt;
                        bool accepted=false;
                        if(!allowed){window.item->face.clearVisual(t);window.item->metrics.cancelVisual();}
                        else if(!current){reply={{"ok",true},{"accepted",false},{"reason","obsolete capture generation"}};}
                        else if(!value["active"].toBool()){window.item->face.clearVisual(t);window.item->metrics.cancelVisual();}
                        else{
                            auto gaze=value["gaze"].toArray();double x=gaze.size()==2?gaze[0].toDouble(2):2,y=gaze.size()==2?gaze[1].toDouble(2):2;
                            double tilt=value["tilt"].toDouble(0),hold=value["hold_seconds"].toDouble(.45);
                            auto name=value["expression"].toString();
                            if(!std::isfinite(x)||!std::isfinite(y)||std::abs(x)>1||std::abs(y)>1||!std::isfinite(tilt)||std::abs(tilt)>.2||
                               !std::isfinite(hold)||hold<.1||hold>.8||(name!="neutral"&&name!="curious"&&name!="content"))throw std::runtime_error("Invalid visual pose");
                            accepted=window.item->face.visualAttention(name.toStdString(),x,y,tilt,t,std::min(hold,1-(t-at)),value["kind"].toString()=="hand");
                            if(accepted&&value["kind"].toString()=="hand")window.item->metrics.visualInput(at,value["detected_at"].toDouble(-1));
                            if(accepted&&value["kind"].toString()=="hand"&&window.hud->ambient&&window.voiceEvent)window.voiceEvent("ambient_cancel");
                            auto vocal=value["vocal_event"].toObject();
                            auto eventId=vocal["event_id"].toString();double triggered=vocal["triggered_at"].toDouble(-1);
                            if(accepted&&window.settings->vocalEnabled()&&value["kind"].toString()=="face"&&value["state"].toString()=="attend"&&
                               !eventId.isEmpty()&&eventId.size()<=64&&std::isfinite(triggered)&&triggered>=t-.4&&triggered<=t+.1){
                                ++vocalArrivals;
                                events.send(root+"/voice.sock",{{"command","vocal"},{"call","recognition"},{"source","arrival"},
                                    {"event_id",eventId},{"triggered_at",triggered},{"expires_at",triggered+.4}});
                            }
                            window.lastVisualAt=at;
                        }
                        if(current)window.visual={{"state",value["state"].toString().left(32)},{"accepted",accepted}};
                        if(reply.isEmpty())reply={{"ok",true},{"accepted",accepted}};
                    }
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
                            window.feedback->configure(value["enabled"].toBool(),strength);window.settings->update();
                        }else if(operation=="preview"){
                            if(window.settings->acousticEnabled())events.send(root+"/voice.sock",{{"command","acoustic_suppress"},{"until",t+2}});
                            if(value.contains("pulse_ms")||value.contains("interval_ms")||value.contains("duration_ms")){
                                auto integer=[&value](const char* key,int low,int high){double number=value[key].toDouble(-1);
                                    if(!std::isfinite(number)||number<low||number>high||number!=std::floor(number))throw std::runtime_error("Invalid bounded haptic pattern");
                                    return int(number);};
                                int pulse=integer("pulse_ms",1,30),interval=integer("interval_ms",40,400),duration=integer("duration_ms",100,1500);
                                window.feedback->preview(pulse,interval,duration);
                            }else if(window.feedback->status()["mode"].toString()!="breathing")window.feedback->purr();
                        }
                        else if(operation=="original"){if(!window.feedback->original())throw std::runtime_error("Could not restore original purr");window.settings->update();}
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
                        if(state!="idle"&&state!="disabled"){window.item->face.clearActivity(t);window.item->objectUntil=0;}
                        window.hud->ambient=value["ambient"].toBool(false);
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
                    else if(command=="social_style") {
                        double stroke=0,hold=0;input>>stroke>>hold;
                        if(!input || !std::isfinite(stroke) || !std::isfinite(hold) || stroke<2.8 || stroke>4.2 || hold<2.8 || hold>4.2)throw std::runtime_error("Invalid social style");
                        window.item->face.socialStyle(stroke,hold,t);reply={{"ok",true}};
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
                        if(windowCapture.valid())throw std::runtime_error("Window capture is busy");
                        QString path=QString::fromStdString(root+"/pip-window.png");
                        auto frame=window.grabWindow();
                        if(frame.isNull())throw std::runtime_error("Window capture failed");
                        capturePeer=peer;capturePeerSize=size;capturePath=path;
                        windowCapture=std::async(std::launch::async,[frame,path]{return frame.save(path);});
                        capturePoll.start(20);
                        deferred=true;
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
                if(!deferred&&size>sizeof(sa_family_t)) sendto(controls.fd,bytes.data(),bytes.size(),MSG_NOSIGNAL,reinterpret_cast<sockaddr*>(&peer),size);
            }
        });
        QTimer visionWatchdog;
        QObject::connect(&visionWatchdog,&QTimer::timeout,&app,[&]{
            if(window.detector["available"].toBool()&&mono()-window.detectorAt>3){
                window.detector["available"]=false;window.detector["reason"]="Local vision worker is unresponsive";
                window.camera->setPassive(false);window.item->face.clearVisual(mono());
            }
        });visionWatchdog.start(500);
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
