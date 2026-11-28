#pragma once
#include <QAbstractVideoFilter>
#include <QVideoFilterRunnable>
#include <QCameraInfo>
#include <QBuffer>
#include <QFile>
#include <QImageReader>
#include <QJsonObject>
#include <QJsonArray>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickPaintedItem>
#include <QPainter>
#include <QPropertyAnimation>
#include <QTimer>
#include <QDateTime>
#include <QSaveFile>
#include <atomic>
#include <chrono>
#include <functional>
#include <future>

class FrameCounter : public QAbstractVideoFilter {
    Q_OBJECT
public:
    std::atomic<uint64_t> frames{0};
    std::atomic<qint64> first{0},last{0};
    QVideoFilterRunnable* createFilterRunnable() override {
        class Filter : public QVideoFilterRunnable {
            FrameCounter* owner;
        public:
            explicit Filter(FrameCounter* o):owner(o){}
            QVideoFrame run(QVideoFrame* input,const QVideoSurfaceFormat&,RunFlags) override {
                qint64 t=std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
                if(owner->frames.fetch_add(1)==0)owner->first=t;
                owner->last=t;
                return *input;
            }
        };
        return new Filter(this);
    }
    void reset(){frames=0;first=0;last=0;}
    double fps() const {auto n=frames.load();auto elapsed=last.load()-first.load();return n>1&&elapsed>0?(n-1)*1e6/elapsed:0;}
};

class CapturedStill : public QQuickPaintedItem {
public:
    QImage image;
    explicit CapturedStill(QQuickItem* parent):QQuickPaintedItem(parent){setVisible(false);setZ(1);}
    void paint(QPainter* painter) override {
        if(image.isNull())return;
        painter->fillRect(boundingRect(),QColor("#030508"));
        QSizeF fitted=image.size();fitted.scale(boundingRect().size(),Qt::KeepAspectRatio);
        painter->drawImage(QRectF((width()-fitted.width())/2,(height()-fitted.height())/2,fitted.width(),fitted.height()),image);
    }
};

class CameraBridge : public QObject {
    Q_OBJECT
    QQmlEngine engine;
    FrameCounter counter;
    QQuickItem* view=nullptr;CapturedStill* still=nullptr;quint64 flashNumber=0,flashes=0;
    QString root,rawPath,frameId,queuedFrame,session,facing="rear",error;
    int generation=0;
    bool opened=false,isReady=false;
    struct Encoded {QString path,id,session,facing,error;int generation;double at;QImage image;};
    std::future<Encoded> encoding;
    QTimer timer;
    void discardRaw(){if(!rawPath.isEmpty())QFile::remove(rawPath);rawPath.clear();}
    void emitMessage(QJsonObject value){if(notify)notify(value);}
public:
    std::function<void(QJsonObject)> notify;
    CameraBridge(QString directory,QQuickItem* parent):QObject(parent),root(directory) {
        engine.rootContext()->setContextProperty("pipCamera",this);
        engine.rootContext()->setContextProperty("pipFrames",&counter);
        QQmlComponent component(&engine,QUrl::fromLocalFile(QCoreApplication::applicationDirPath()+"/camera-view.qml"));
        QObject* object=component.create();
        view=qobject_cast<QQuickItem*>(object);
        if(!view)throw std::runtime_error(component.errorString().toStdString());
        view->setParent(this);view->setParentItem(parent);view->setZ(0);view->setVisible(false);
        still=new CapturedStill(parent);
        connect(&timer,&QTimer::timeout,this,[this]{
            if(encoding.valid()&&encoding.wait_for(std::chrono::seconds(0))==std::future_status::ready){
                auto result=encoding.get();
                if(!opened||result.generation!=generation||result.session!=session||!queuedFrame.isEmpty())QFile::remove(result.path);
                else if(!result.error.isEmpty())failed(generation,result.error);
                else {
                still->image=result.image;still->setOpacity(1);still->setVisible(true);still->update();
                auto number=++flashNumber;++flashes;
                auto* fade=new QPropertyAnimation(still,"opacity",this);fade->setDuration(200);fade->setStartValue(1);fade->setEndValue(0);fade->start(QAbstractAnimation::DeleteWhenStopped);
                QTimer::singleShot(210,this,[this,number]{if(number==flashNumber){still->setVisible(false);still->image=QImage();still->update();}});
                emitMessage({{"event","camera"},{"state","frame"},{"session_id",session},{"camera_generation",generation},
                    {"frame_id",result.id},{"path",result.path},{"facing",result.facing},{"captured_at",result.at}});
                }
            }
            if(opened&&isReady&&view->property("captureReady").toBool()&&!queuedFrame.isEmpty()&&rawPath.isEmpty()&&!encoding.valid()){
                QString id=queuedFrame;queuedFrame.clear();capture(id);
            }
        });timer.start(20);
    }
    ~CameraBridge(){stop();if(encoding.valid()){auto result=encoding.get();QFile::remove(result.path);}delete still;delete view;}
    void layout(double width,double height){view->setWidth(width);view->setHeight(height);still->setWidth(width);still->setHeight(height);}
    void start(QString id,int gen,QString selected){
        stop();session=id;generation=gen;facing=selected;opened=true;error.clear();counter.reset();
        QString device;
        for(const auto& info:QCameraInfo::availableCameras()) {
            if(info.position()==(facing=="front"?QCamera::FrontFace:QCamera::BackFace)){device=info.deviceName();break;}
        }
        // The verified UT backend also exposes stable numeric device identifiers.
        if(device.isEmpty())device=facing=="front"?"1":"0";
        view->setVisible(true);view->setOpacity(0);
        QMetaObject::invokeMethod(view,"start",Q_ARG(QVariant,device),Q_ARG(QVariant,generation));
    }
    void stop(){
        opened=false;isReady=false;queuedFrame.clear();discardRaw();
        ++flashNumber;if(still){still->setVisible(false);still->image=QImage();}
        if(view){QMetaObject::invokeMethod(view,"stop");
            auto* fade=new QPropertyAnimation(view,"opacity",this);fade->setDuration(250);fade->setEndValue(0);fade->start(QAbstractAnimation::DeleteWhenStopped);
            QTimer::singleShot(255,this,[this]{if(!opened)view->setVisible(false);});}
    }
    void capture(QString id){
        if(!opened||!isReady)throw std::runtime_error("Camera is not ready");
        // A newer utterance may supersede a capture before Qt has delivered its
        // JPEG. Keep only its replacement; never block the GUI or close a valid
        // camera just because the old encoder/capture is still unwinding.
        if(!rawPath.isEmpty()||encoding.valid()||!view->property("captureReady").toBool()){queuedFrame=id;return;}
        frameId=id;rawPath=root+"/camera-raw-"+id+".jpg";
        QMetaObject::invokeMethod(view,"capture",Q_ARG(QVariant,rawPath));
    }
    QJsonObject status() const{return {{"open",opened},{"ready",isReady},{"generation",generation},
        {"qml_status",view->property("actualStatus").toInt()},{"qml_state",view->property("actualState").toInt()},{"capture_ready",view->property("captureReady").toBool()},{"focus_mode",view->property("focusMode").toInt()},
        {"focus_modes",QJsonArray::fromVariantList(view->property("focusModes").toList())},
        {"facing",facing},{"capture_flashes",double(flashes)},{"still_visible",still&&still->isVisible()},{"preview_opacity",view->opacity()},{"preview_frames",double(counter.frames.load())},{"preview_fps",counter.fps()},{"error",error}};}
public slots:
    void ready(int gen){if(!opened||gen!=generation)return;isReady=true;
        auto* fade=new QPropertyAnimation(view,"opacity",this);fade->setDuration(250);fade->setEndValue(1);fade->start(QAbstractAnimation::DeleteWhenStopped);
        emitMessage({{"event","camera"},{"state","ready"},{"session_id",session},{"camera_generation",generation}});}
    void failed(int gen,QString message){if(!opened||gen!=generation)return;error=message.left(200);emitMessage({{"event","camera"},{"state","error"},{"session_id",session},{"camera_generation",generation},{"error",error}});}
    void saved(QString path){
        if(path!=rawPath||!opened){QFile::remove(path);return;}
        rawPath.clear();
        Encoded meta{root+"/frame-"+frameId+".jpg",frameId,session,facing,QString(),generation,QDateTime::currentMSecsSinceEpoch()/1000.,QImage()};
        encoding=std::async(std::launch::async,[path,meta]()mutable{
            QImageReader reader(path);reader.setAutoTransform(true);QImage image=reader.read();QFile::remove(path);
            if(image.isNull()){meta.error="Could not decode the camera image";return meta;}
            if(image.width()>1024||image.height()>1024)image=image.scaled(1024,1024,Qt::KeepAspectRatio,Qt::SmoothTransformation);
            QByteArray jpeg;
            do {jpeg.clear();QBuffer buffer(&jpeg);buffer.open(QIODevice::WriteOnly);image.save(&buffer,"JPEG",75);
                if(jpeg.size()<=512*1024)break;
                image=image.scaled(image.width()*3/4,image.height()*3/4,Qt::KeepAspectRatio,Qt::SmoothTransformation);
            }while(image.width()>32&&image.height()>32);
            meta.image=QImage::fromData(jpeg,"JPEG");
            QSaveFile file(meta.path);
            if(jpeg.isEmpty()||jpeg.size()>512*1024||!file.open(QIODevice::WriteOnly)||file.write(jpeg)!=jpeg.size()||!file.commit())meta.error="Could not encode camera frame";
            QFile::setPermissions(meta.path,QFile::ReadOwner|QFile::WriteOwner);
            return meta;
        });
    }
};
