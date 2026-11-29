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
#include <QPointer>
#include <QTimer>
#include <QDateTime>
#include <QSaveFile>
#include <QJsonDocument>
#include <QLibrary>
#include <QMatrix4x4>
#include <QOpenGLContext>
#include <QOpenGLFunctions>
#include <QOpenGLFramebufferObject>
#include <QOpenGLShaderProgram>
#include <QTransform>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <functional>
#include <future>
#include <memory>
#include <mutex>
#include <thread>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

class FrameCounter : public QAbstractVideoFilter {
    Q_OBJECT
    struct Sample {QImage image;double at=0;quint64 epoch=0;int rotation=0;bool flip=false,mirror=true;};
    std::mutex mutex;
    std::condition_variable changed;
    Sample latest;
    bool ending=false;
    std::thread worker;
    QString destination;
    std::atomic<bool> sampling{false};
    std::atomic<quint64> sampleEpoch{0};
    std::atomic<int> rotation{0};
    std::atomic<int> appliedRotation{-1};
    std::atomic<int> appliedHorizontalMirror{-1};
    using TextureTransform=void(*)(void*,float*);
    TextureTransform textureTransform=nullptr;
    void publish(QImage image,double at,bool flip,bool androidExternal) {
        std::unique_lock<std::mutex> lock(mutex,std::try_to_lock);
        if(!lock||!sampling){++dropped;return;}
        if(!latest.image.isNull())++dropped;
        int clockwise=rotation.load();
        // Qt mapped frames use the anti-clockwise sensor correction. Android
        // OES readback uses the opposite convention after the producer matrix.
        // Applying Qt's sign to the Fairphone's OES frames inverted the image.
        if(androidExternal)clockwise=(360-clockwise)%360;
        appliedRotation=clockwise;
        // The libhybris front-camera producer already supplies the horizontal
        // mirror. Repeating it made gaze move opposite the user's hand.
        appliedHorizontalMirror=androidExternal?0:1;
        latest={std::move(image),at,sampleEpoch.load(),clockwise,flip,!androidExternal};
        changed.notify_one();
    }
    void encodeFrames() {
        int socket=::socket(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
        sockaddr_un address{};address.sun_family=AF_UNIX;
        QByteArray path=destination.toLocal8Bit();
        bool valid=path.size()<int(sizeof(address.sun_path));
        if(valid)std::memcpy(address.sun_path,path.constData(),path.size()+1);
        for(;;){
            Sample sample;
            {std::unique_lock<std::mutex> lock(mutex);changed.wait(lock,[this]{return ending||!latest.image.isNull();});
                if(ending)break;
                sample=std::move(latest);latest=Sample();}
            if(sample.flip)sample.image=sample.image.mirrored(false,true);
            if(sample.rotation)sample.image=sample.image.transformed(QTransform().rotate(sample.rotation));
            // Front-camera gaze uses display-facing (mirror) coordinates.
            if(sample.mirror)sample.image=sample.image.mirrored(true,false);
            QByteArray jpeg;QBuffer buffer(&jpeg);buffer.open(QIODevice::WriteOnly);sample.image.save(&buffer,"JPEG",65);
            QJsonObject header{{"at",sample.at},{"captured_at",QDateTime::currentMSecsSinceEpoch()/1000.},
                {"width",sample.image.width()},{"height",sample.image.height()},{"rotation",0},{"mirrored",false},
                {"generation",double(sample.epoch)}};
            QByteArray packet=QJsonDocument(header).toJson(QJsonDocument::Compact)+'\n'+jpeg;
            std::lock_guard<std::mutex> lock(mutex);
            if(!sampling||sample.epoch!=sampleEpoch)continue;
            if(socket>=0&&valid&&!jpeg.isEmpty()&&packet.size()<=60*1024&&
                    ::sendto(socket,packet.constData(),packet.size(),MSG_DONTWAIT|MSG_NOSIGNAL,
                        reinterpret_cast<sockaddr*>(&address),sizeof(address))==packet.size()){
                ++sent;lastSent=sample.at;
            }else ++dropped;
        }
        if(socket>=0)::close(socket);
    }
public:
    std::atomic<uint64_t> frames{0};
    std::atomic<qint64> first{0},last{0};
    std::atomic<uint64_t> sent{0},dropped{0},sampleFailures{0},textureSamples{0},mappedSamples{0};
    std::atomic<double> lastSent{0},lastSampled{0},maxReadbackMs{0};
    explicit FrameCounter(QString path):destination(std::move(path)) {
        // Optional Ubuntu Touch adaptation: all other backends use mapped frames
        // or ordinary GL textures without depending on libhybris.
        textureTransform=reinterpret_cast<TextureTransform>(QLibrary::resolve("camera",1,"android_camera_get_preview_texture_transformation"));
        worker=std::thread([this]{encodeFrames();});
    }
    ~FrameCounter(){capture(false);{std::lock_guard<std::mutex> lock(mutex);ending=true;changed.notify_one();}if(worker.joinable())worker.join();}
    void capture(bool on,int clockwise=0){std::lock_guard<std::mutex> lock(mutex);sampling=on;rotation=clockwise;appliedRotation=-1;appliedHorizontalMirror=-1;++sampleEpoch;latest=Sample();}
    QJsonObject captureStatus() const {return {{"frames_sent",double(sent.load())},{"frames_dropped",double(dropped.load())},
        {"sample_failures",double(sampleFailures.load())},{"texture_samples",double(textureSamples.load())},
        {"mapped_samples",double(mappedSamples.load())},{"last_frame_at",lastSent.load()},{"last_sample_at",lastSampled.load()},
        {"generation",double(sampleEpoch.load())},{"applied_rotation",appliedRotation.load()},
        {"applied_horizontal_mirror",appliedHorizontalMirror.load()},{"max_readback_ms",maxReadbackMs.load()}};}
    QVideoFilterRunnable* createFilterRunnable() override {
        class Filter : public QVideoFilterRunnable {
            FrameCounter* owner;
            qint64 previousSample=0;
            std::unique_ptr<QOpenGLShaderProgram> program;
            std::unique_ptr<QOpenGLFramebufferObject> target;
            bool externalShader=false;
            QImage readTexture(QVideoFrame* input) {
                auto* context=QOpenGLContext::currentContext();if(!context)return QImage();
                auto* gl=context->functions();bool external=input->metaData("CamControl").isValid();
                if(external&&!owner->textureTransform)return QImage();
                GLuint texture=input->handle().toUInt();if(!texture)return QImage();
                GLint framebuffer,viewport[4],active,texture2d,externalTexture=0,currentProgram,arrayBuffer;
                gl->glGetIntegerv(GL_FRAMEBUFFER_BINDING,&framebuffer);gl->glGetIntegerv(GL_VIEWPORT,viewport);
                gl->glGetIntegerv(GL_ACTIVE_TEXTURE,&active);gl->glActiveTexture(GL_TEXTURE0);
                gl->glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture2d);
                if(external)gl->glGetIntegerv(0x8D67,&externalTexture);
                gl->glGetIntegerv(GL_CURRENT_PROGRAM,&currentProgram);gl->glGetIntegerv(GL_ARRAY_BUFFER_BINDING,&arrayBuffer);
                bool blend=gl->glIsEnabled(GL_BLEND),depth=gl->glIsEnabled(GL_DEPTH_TEST),scissor=gl->glIsEnabled(GL_SCISSOR_TEST),cull=gl->glIsEnabled(GL_CULL_FACE),stencil=gl->glIsEnabled(GL_STENCIL_TEST);
                GLboolean colorMask[4];gl->glGetBooleanv(GL_COLOR_WRITEMASK,colorMask);
                struct Attribute {GLint enabled,size,type,normal,stride,buffer;void* pointer;};Attribute attributes[2];
                for(int i=0;i<2;++i){auto& a=attributes[i];gl->glGetVertexAttribiv(i,GL_VERTEX_ATTRIB_ARRAY_ENABLED,&a.enabled);
                    gl->glGetVertexAttribiv(i,GL_VERTEX_ATTRIB_ARRAY_SIZE,&a.size);gl->glGetVertexAttribiv(i,GL_VERTEX_ATTRIB_ARRAY_TYPE,&a.type);
                    gl->glGetVertexAttribiv(i,GL_VERTEX_ATTRIB_ARRAY_NORMALIZED,&a.normal);gl->glGetVertexAttribiv(i,GL_VERTEX_ATTRIB_ARRAY_STRIDE,&a.stride);
                    gl->glGetVertexAttribiv(i,GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING,&a.buffer);gl->glGetVertexAttribPointerv(i,GL_VERTEX_ATTRIB_ARRAY_POINTER,&a.pointer);}
                auto restore=[&]{for(int i=0;i<2;++i){auto& a=attributes[i];gl->glBindBuffer(GL_ARRAY_BUFFER,a.buffer);
                        gl->glVertexAttribPointer(i,a.size,a.type,a.normal,a.stride,a.pointer);if(a.enabled)gl->glEnableVertexAttribArray(i);else gl->glDisableVertexAttribArray(i);}
                    gl->glBindBuffer(GL_ARRAY_BUFFER,arrayBuffer);gl->glUseProgram(currentProgram);
                    gl->glBindTexture(GL_TEXTURE_2D,texture2d);if(external)gl->glBindTexture(0x8D65,externalTexture);gl->glActiveTexture(active);
                    gl->glBindFramebuffer(GL_FRAMEBUFFER,framebuffer);gl->glViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
                    gl->glColorMask(colorMask[0],colorMask[1],colorMask[2],colorMask[3]);
                    if(blend)gl->glEnable(GL_BLEND);
                    if(depth)gl->glEnable(GL_DEPTH_TEST);
                    if(scissor)gl->glEnable(GL_SCISSOR_TEST);
                    if(cull)gl->glEnable(GL_CULL_FACE);
                    if(stencil)gl->glEnable(GL_STENCIL_TEST);};
                if(!program||externalShader!=external){
                    program.reset(new QOpenGLShaderProgram);externalShader=external;
                    QByteArray fragment=external?"#extension GL_OES_EGL_image_external : require\nuniform samplerExternalOES tex;\n":"uniform sampler2D tex;\n";
                    fragment+="varying highp vec2 uv;void main(){gl_FragColor=texture2D(tex,uv);}";
                    bool ok=program->addShaderFromSourceCode(QOpenGLShader::Vertex,
                        "attribute highp vec2 pos;attribute highp vec2 coords;uniform highp mat4 transform;varying highp vec2 uv;void main(){gl_Position=vec4(pos,0.,1.);uv=(transform*vec4(coords,0.,1.)).xy;}")&&
                        program->addShaderFromSourceCode(QOpenGLShader::Fragment,fragment);
                    program->bindAttributeLocation("pos",0);program->bindAttributeLocation("coords",1);
                    if(!ok||!program->link()){program.reset();restore();return QImage();}
                }
                QSize size=input->size();size.scale(320,320,Qt::KeepAspectRatio);
                if(!target||target->size()!=size)target.reset(new QOpenGLFramebufferObject(size));
                if(!target->isValid()||!target->bind()||!program->bind()){restore();return QImage();}
                gl->glViewport(0,0,size.width(),size.height());gl->glDisable(GL_BLEND);gl->glDisable(GL_DEPTH_TEST);gl->glDisable(GL_SCISSOR_TEST);gl->glDisable(GL_CULL_FACE);gl->glDisable(GL_STENCIL_TEST);gl->glColorMask(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);
                gl->glBindTexture(external?0x8D65:GL_TEXTURE_2D,texture);
                QMatrix4x4 matrix;
                if(external){float data[16];owner->textureTransform(input->metaData("CamControl").value<void*>(),data);matrix=QMatrix4x4(data).transposed();}
                program->setUniformValue("transform",matrix);program->setUniformValue("tex",0);
                const GLfloat positions[]={-1,-1,1,-1,-1,1,1,1},coordinates[]={0,0,1,0,0,1,1,1};
                gl->glBindBuffer(GL_ARRAY_BUFFER,0);program->setAttributeArray(0,GL_FLOAT,positions,2);program->setAttributeArray(1,GL_FLOAT,coordinates,2);
                program->enableAttributeArray(0);program->enableAttributeArray(1);gl->glDrawArrays(GL_TRIANGLE_STRIP,0,4);
                QImage image(size,QImage::Format_RGBA8888);gl->glReadPixels(0,0,size.width(),size.height(),GL_RGBA,GL_UNSIGNED_BYTE,image.bits());
                restore();return image;
            }
        public:
            explicit Filter(FrameCounter* o):owner(o){}
            QVideoFrame run(QVideoFrame* input,const QVideoSurfaceFormat&,RunFlags) override {
                qint64 t=std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
                if(owner->frames.fetch_add(1)==0)owner->first=t;
                owner->last=t;
                if(owner->sampling&&t-previousSample>=500000){
                    previousSample=t;auto started=std::chrono::steady_clock::now();QImage image;bool flip=false,androidExternal=false;
                    if(input->handleType()==QAbstractVideoBuffer::GLTextureHandle){image=readTexture(input);flip=true;
                        androidExternal=input->metaData("CamControl").isValid();if(!image.isNull())++owner->textureSamples;}
                    else {QVideoFrame mapped=*input;auto format=QVideoFrame::imageFormatFromPixelFormat(mapped.pixelFormat());
                        if(format!=QImage::Format_Invalid&&mapped.map(QAbstractVideoBuffer::ReadOnly)){
                            image=QImage(mapped.bits(),mapped.width(),mapped.height(),mapped.bytesPerLine(),format).scaled(320,320,Qt::KeepAspectRatio,Qt::FastTransformation).copy();mapped.unmap();++owner->mappedSamples;}}
                    double elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-started).count();
                    if(elapsed>owner->maxReadbackMs)owner->maxReadbackMs=elapsed;
                    if(image.isNull())++owner->sampleFailures;
                    else {owner->lastSampled=t/1e6;owner->publish(std::move(image),t/1e6,flip,androidExternal);}
                }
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
    QPointer<QPropertyAnimation> previewFade;
    QString root,rawPath,frameId,queuedFrame,session,facing="rear",error;
    int generation=0,backendGeneration=0,passiveRotation=0;
    bool opened=false,isReady=false,passiveEnabled=false,foreground=false,passiveOpen=false,passiveReady=false;
    QString passiveError;
    double passiveStarted=0,passiveRetryAt=0;
    struct Encoded {QString path,id,session,facing,error;int generation;double at;QImage image;};
    std::future<Encoded> encoding;
    QTimer timer;
    void discardRaw(){if(!rawPath.isEmpty())QFile::remove(rawPath);rawPath.clear();}
    void emitMessage(QJsonObject value){if(notify)notify(value);}
    static double clock(){return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();}
    void previewOpacity(double value,int duration=0){
        if(previewFade)previewFade->stop();
        if(!duration){view->setOpacity(value);return;}
        previewFade=new QPropertyAnimation(view,"opacity",this);previewFade->setDuration(duration);
        previewFade->setEndValue(value);previewFade->start(QAbstractAnimation::DeleteWhenStopped);
    }
    QString deviceFor(QString selected,bool fallback=true) {
        for(const auto& info:QCameraInfo::availableCameras()) {
            if(info.position()==(selected=="front"?QCamera::FrontFace:QCamera::BackFace)){
                if(selected=="front")passiveRotation=(360-info.orientation())%360;
                return info.deviceName();
            }
        }
        return fallback?(selected=="front"?"1":"0"):QString();
    }
    void stopPassive(){
        counter.capture(false);passiveOpen=false;passiveReady=false;
        if(!opened&&view){++backendGeneration;QMetaObject::invokeMethod(view,"stop");view->setVisible(false);}
    }
    void failPassive(QString message){
        passiveError=message.left(200);passiveRetryAt=clock()+5;stopPassive();
    }
    void reconcilePassive(){
        if(!passiveEnabled||!foreground||opened){if(passiveOpen)stopPassive();return;}
        if(passiveOpen||clock()<passiveRetryAt)return;
        QString device=deviceFor("front",false);
        if(device.isEmpty()){passiveError="Front camera unavailable";passiveRetryAt=clock()+5;return;}
        passiveError.clear();passiveOpen=true;passiveReady=false;++backendGeneration;
        passiveStarted=clock();
        counter.reset();counter.capture(false);
        previewOpacity(1);view->setVisible(true);
        QMetaObject::invokeMethod(view,"start",Q_ARG(QVariant,device),Q_ARG(QVariant,backendGeneration),Q_ARG(QVariant,true));
    }
public:
    std::function<void(QJsonObject)> notify;
    CameraBridge(QString directory,QQuickItem* parent):QObject(parent),counter(directory+"/vision-frames.sock"),root(directory) {
        engine.rootContext()->setContextProperty("pipCamera",this);
        engine.rootContext()->setContextProperty("pipFrames",&counter);
        QQmlComponent component(&engine,QUrl::fromLocalFile(QCoreApplication::applicationDirPath()+"/camera-view.qml"));
        QObject* object=component.create();
        view=qobject_cast<QQuickItem*>(object);
        if(!view)throw std::runtime_error(component.errorString().toStdString());
        view->setParent(this);view->setParentItem(parent);view->setZ(0);view->setVisible(false);
        still=new CapturedStill(parent);
        connect(&timer,&QTimer::timeout,this,[this]{
            double now=clock();
            if(passiveOpen&&now-(passiveReady?std::max(passiveStarted,counter.lastSampled.load()):passiveStarted)>8)
                failPassive(passiveReady?"Camera frames are unavailable":"Camera took too long to start");
            if(!passiveOpen&&passiveEnabled&&foreground&&!opened&&now>=passiveRetryAt)reconcilePassive();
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
    ~CameraBridge(){passiveEnabled=false;stop();if(encoding.valid()){auto result=encoding.get();QFile::remove(result.path);}delete still;delete view;}
    void setPassive(bool enabled){if(passiveEnabled!=enabled){passiveEnabled=enabled;if(!enabled)passiveRetryAt=0;}reconcilePassive();}
    void setForeground(bool active){foreground=active;reconcilePassive();}
    QJsonObject passiveStatus() const {
        auto value=counter.captureStatus();value["enabled"]=passiveEnabled;value["foreground"]=foreground;
        value["active"]=passiveOpen;value["ready"]=passiveReady;value["suspended"]=passiveEnabled&&(!foreground||opened);
        value["error"]=passiveError;value["facing"]="front";value["rotation"]=passiveRotation;
        value["sample_fps_limit"]=2;value["started_at"]=passiveStarted;
        value["retry_after_seconds"]=std::max(0.,passiveRetryAt-clock());return value;
    }
    void layout(double width,double height){view->setWidth(width);view->setHeight(height);still->setWidth(width);still->setHeight(height);}
    void start(QString id,int gen,QString selected){
        // Mark the explicit owner before stopping so no passive restart can race
        // the explicit camera's acquisition.
        opened=true;counter.capture(false);passiveOpen=false;passiveReady=false;
        isReady=false;queuedFrame.clear();discardRaw();
        ++flashNumber;still->setVisible(false);still->image=QImage();
        session=id;generation=gen;facing=selected;error.clear();counter.reset();++backendGeneration;
        QString device=deviceFor(facing);
        view->setVisible(true);previewOpacity(0);
        QMetaObject::invokeMethod(view,"start",Q_ARG(QVariant,device),Q_ARG(QVariant,backendGeneration),Q_ARG(QVariant,false));
    }
    void stop(){
        opened=false;isReady=false;queuedFrame.clear();discardRaw();
        ++flashNumber;if(still){still->setVisible(false);still->image=QImage();}
        counter.capture(false);passiveOpen=false;passiveReady=false;++backendGeneration;
        if(view){QMetaObject::invokeMethod(view,"stop");
            if(!passiveEnabled||!foreground)previewOpacity(0,250);
            QTimer::singleShot(255,this,[this]{if(!opened&&!passiveOpen)view->setVisible(false);});}
        reconcilePassive();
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
    void ready(int gen){if(gen!=backendGeneration)return;
        if(passiveOpen){passiveReady=true;counter.capture(true,passiveRotation);return;}
        if(!opened)return;
        isReady=true;
        previewOpacity(1,250);
        emitMessage({{"event","camera"},{"state","ready"},{"session_id",session},{"camera_generation",generation}});}
    void backendFailed(int gen,QString message){if(gen!=backendGeneration)return;
        if(passiveOpen){failPassive(message);return;}
        failed(generation,message);}
    void failed(int gen,QString message){if(!opened||gen!=generation)return;
        error=message.left(200);emitMessage({{"event","camera"},{"state","error"},{"session_id",session},{"camera_generation",generation},{"error",error}});}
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
