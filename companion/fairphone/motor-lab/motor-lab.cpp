#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickWindow>
#include <QQuickItem>
#include <QElapsedTimer>
#include <QTimer>
#include <QFile>
#include <QSaveFile>
#include <QDir>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QSocketNotifier>
#include <QMouseEvent>
#include <QTouchEvent>
#include <QTouchDevice>
#include <QJsonArray>
#include <QMap>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/stat.h>
#include <unistd.h>
#include <cstring>
#include <csignal>

static volatile std::sig_atomic_t stopping=0;
static void requestStop(int){stopping=1;}

class LabControl : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool systemAllowed READ allowed NOTIFY policyChanged)
    QElapsedTimer monotonic;
    QTimer heartbeat;
    QProcess silentMonitor,vibrateMonitor;
    bool silent=false,vibrate=true,haveSilent=false,haveVibrate=false;
    QString settings,profileTarget;
public:
    QObject* root=nullptr;
    explicit LabControl(QString file,QString target):settings(file),profileTarget(target){
        monotonic.start();heartbeat.setInterval(5);heartbeat.setTimerType(Qt::PreciseTimer);
        connect(&heartbeat,&QTimer::timeout,this,[this]{if(root)QMetaObject::invokeMethod(root,"advance");});
        policy(&silentMonitor,"com.lomiri.touch.sound","silent-mode",true);
        policy(&vibrateMonitor,"com.lomiri.notifications.settings.applications","vibrate-silent-mode",false);
    }
    ~LabControl(){heartbeat.stop();for(auto* monitor:{&silentMonitor,&vibrateMonitor}){monitor->terminate();monitor->waitForFinished(250);}}
    bool allowed() const{return haveSilent&&(!silent||(haveVibrate&&vibrate));}
    void policy(QProcess* monitor,QString schema,QString key,bool isSilent){
        auto apply=[this,isSilent](QByteArray bytes){
            auto text=QString::fromUtf8(bytes).trimmed();if(!text.endsWith("true")&&!text.endsWith("false"))return;
            if(isSilent){silent=text.endsWith("true");haveSilent=true;}else{vibrate=text.endsWith("true");haveVibrate=true;}
            emit policyChanged();
        };
        auto* initial=new QProcess(this);
        connect(initial,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[initial,apply](int,QProcess::ExitStatus){apply(initial->readAllStandardOutput());initial->deleteLater();});
        auto guard=QCoreApplication::applicationDirPath()+"/pip-guard";
        initial->start(guard,QStringList{"gsettings","get",schema,key});
        connect(monitor,&QProcess::readyReadStandardOutput,this,[monitor,apply]{apply(monitor->readAllStandardOutput());});
        monitor->start(guard,QStringList{"gsettings","monitor",schema,key});
    }
    Q_INVOKABLE double now() const{return monotonic.elapsed();}
    Q_INVOKABLE void playing(bool value){if(value)heartbeat.start();else heartbeat.stop();}
    QVariantMap read(QString path){QFile file(path);return file.open(QIODevice::ReadOnly)?QJsonDocument::fromJson(file.readAll()).object().toVariantMap():QVariantMap();}
    bool write(QString path,QVariantMap value){
        QDir().mkpath(QFileInfo(path).absolutePath());QSaveFile file(path);
        if(!file.open(QIODevice::WriteOnly))return false;
        file.setPermissions(QFile::ReadOwner|QFile::WriteOwner);file.write(QJsonDocument(QJsonObject::fromVariantMap(value)).toJson());return file.commit();
    }
    Q_INVOKABLE QVariantMap load(){return read(settings);}
    Q_INVOKABLE bool save(QVariantMap value){return write(settings,value);}
    Q_INVOKABLE QVariantMap loadPurr(){return read(QFileInfo(settings).absolutePath()+"/purr-profile.json");}
    Q_INVOKABLE bool savePurr(QVariantMap value){return write(QFileInfo(settings).absolutePath()+"/purr-profile.json",value);}
    Q_INVOKABLE bool applyPurr(QVariantMap value){return !profileTarget.isEmpty()&&write(profileTarget,value);}
    Q_INVOKABLE bool canApply() const{return !profileTarget.isEmpty();}

protected:
    bool eventFilter(QObject* object,QEvent* event) override {
        if(event->type()==QEvent::Expose){auto* window=qobject_cast<QQuickWindow*>(object);
            if(window&&root){bool active=window->isActive()&&window->isExposed();root->setProperty("foreground",active);
                if(!active)QMetaObject::invokeMethod(root,"stopAll");}}
        return QObject::eventFilter(object,event);
    }
signals:
    void policyChanged();
};

int main(int argc,char** argv){
    QGuiApplication app(argc,argv);app.setApplicationName("Pip Motor Lab");
    QString settings=QDir::homePath()+"/.local/state/pip-motor-lab/settings.json";
    QString socketPath=qEnvironmentVariable("XDG_RUNTIME_DIR")+"/pip-motor-lab.sock";
    QString profileTarget;
    for(auto arg:app.arguments()){
        if(arg.startsWith("--settings="))settings=arg.mid(11);
        if(arg.startsWith("--profile-target="))profileTarget=arg.mid(17);
    }
    LabControl control(settings,profileTarget);QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty("labClock",&control);
    engine.load(QUrl::fromLocalFile(QCoreApplication::applicationDirPath()+"/motor-lab.qml"));
    if(engine.rootObjects().isEmpty())return 2;
    QObject* root=engine.rootObjects().first();control.root=root;
    auto* window=qobject_cast<QQuickWindow*>(root);if(!window)return 3;
    window->installEventFilter(&control);
    std::signal(SIGTERM,requestStop);std::signal(SIGINT,requestStop);
    QTimer shutdown;shutdown.setInterval(50);QObject::connect(&shutdown,&QTimer::timeout,&app,[&app]{if(stopping)app.quit();});shutdown.start();
    auto stop=[root]{QMetaObject::invokeMethod(root,"stopAll");};
    QObject::connect(&app,&QGuiApplication::applicationStateChanged,root,[root,stop](Qt::ApplicationState state){root->setProperty("foreground",state==Qt::ApplicationActive);if(state!=Qt::ApplicationActive)stop();});
    QObject::connect(window,&QWindow::activeChanged,root,[window,root,stop]{bool active=window->isActive()&&window->isExposed();root->setProperty("foreground",active);if(!active)stop();});
    QObject::connect(&app,&QCoreApplication::aboutToQuit,root,stop);
    int fd=::socket(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
    sockaddr_un address{};address.sun_family=AF_UNIX;auto path=socketPath.toLocal8Bit();
    if(fd<0||path.size()>=int(sizeof(address.sun_path)))return 4;
    std::memcpy(address.sun_path,path.constData(),size_t(path.size()+1));::unlink(address.sun_path);
    if(::bind(fd,reinterpret_cast<sockaddr*>(&address),sizeof(address))<0){::close(fd);return 5;}
    ::chmod(address.sun_path,0600);
    QTouchDevice touchDevice;touchDevice.setType(QTouchDevice::TouchScreen);touchDevice.setCapabilities(QTouchDevice::Position);
    QMap<int,QPointF> touches;
    QSocketNotifier notifier(fd,QSocketNotifier::Read);
    QObject::connect(&notifier,&QSocketNotifier::activated,root,[fd,root,window,&touchDevice,&touches]{
        for(;;){char bytes[8192];sockaddr_un peer{};socklen_t size=sizeof(peer);
            auto length=::recvfrom(fd,bytes,sizeof(bytes),0,reinterpret_cast<sockaddr*>(&peer),&size);if(length<0)break;
            auto document=QJsonDocument::fromJson(QByteArray(bytes,int(length)));QJsonObject response;
            if(!document.isObject())response={{"ok",false},{"error","Expected JSON object"}};
            else if(document.object()["command"].toString()=="capture"){
                auto file=qEnvironmentVariable("XDG_RUNTIME_DIR")+"/pip-motor-lab-preview.png";
                response={{"ok",window->grabWindow().save(file)},{"path",file}};
            }else if(document.object()["command"].toString()=="touch"){
                auto value=document.object();int id=value["id"].toInt(-1);auto phase=value["phase"].toString();
                QPointF position(value["x"].toDouble(-1),value["y"].toDouble(-1));
                if(value.contains("target")){auto* target=root->findChild<QQuickItem*>(value["target"].toString());
                    if(target)position=target->mapToScene(QPointF(target->width()*value["fraction"].toDouble(.5),target->height()/2));}
                bool press=phase=="press",release=phase=="release";
                if(id<0||id>9||(!press&&!release&&phase!="move")||position.x()<0||position.y()<0||position.x()>=window->width()||position.y()>=window->height()||(!press&&!touches.contains(id)))response={{"ok",false},{"error","Invalid touch"}};
                else{
                    bool first=touches.isEmpty();touches[id]=position;QList<QTouchEvent::TouchPoint> points;Qt::TouchPointStates states;
                    for(auto it=touches.cbegin();it!=touches.cend();++it){QTouchEvent::TouchPoint point(it.key());auto state=it.key()==id?(press?Qt::TouchPointPressed:release?Qt::TouchPointReleased:Qt::TouchPointMoved):Qt::TouchPointStationary;
                        point.setState(state);point.setPos(it.value());point.setScenePos(it.value());point.setScreenPos(window->mapToGlobal(it.value().toPoint()));points<<point;states|=state;}
                    if(release)touches.remove(id);
                    QTouchEvent event(first?QEvent::TouchBegin:touches.isEmpty()?QEvent::TouchEnd:QEvent::TouchUpdate,&touchDevice,Qt::NoModifier,states,points);
                    QCoreApplication::sendEvent(window,&event);response={{"ok",true},{"synthetic",true}};
                }
            }else if(document.object()["command"].toString()=="pointer"){
                auto value=document.object();auto phase=value["phase"].toString();double x=value["x"].toDouble(-1),y=value["y"].toDouble(-1);
                if(value.contains("target")){auto* target=root->findChild<QQuickItem*>(value["target"].toString());
                    if(target){auto center=target->mapToScene(QPointF(target->width()/2,target->height()/2));x=center.x();y=center.y();}}
                if(x<0||x>=window->width()||y<0||y>=window->height()||(phase!="press"&&phase!="move"&&phase!="release"))response={{"ok",false},{"error","Invalid test pointer"}};
                else {
                    auto type=phase=="press"?QEvent::MouseButtonPress:phase=="release"?QEvent::MouseButtonRelease:QEvent::MouseMove;
                    auto button=phase=="move"?Qt::NoButton:Qt::LeftButton;auto buttons=phase=="release"?Qt::NoButton:Qt::LeftButton;
                    QMouseEvent event(type,QPointF(x,y),QPointF(x,y),QPointF(x,y),button,buttons,Qt::NoModifier,Qt::MouseEventSynthesizedByApplication);
                    QCoreApplication::sendEvent(window,&event);response={{"ok",true},{"synthetic",true}};
                }
            }else{
                QVariant returned;
                QMetaObject::invokeMethod(root,"command",Q_RETURN_ARG(QVariant,returned),Q_ARG(QVariant,document.object().toVariantMap()));
                response=QJsonDocument::fromJson(returned.toString().toUtf8()).object();
            }
            auto encoded=QJsonDocument(response).toJson(QJsonDocument::Compact);
            ::sendto(fd,encoded.constData(),size_t(encoded.size()),MSG_NOSIGNAL,reinterpret_cast<sockaddr*>(&peer),size);
        }
    });
    window->showFullScreen();int result=app.exec();stop();::close(fd);::unlink(address.sun_path);return result;
}
#include "motor-lab.moc"
