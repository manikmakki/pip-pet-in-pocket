#pragma once
#include <QObject>
#include <QQmlEngine>
#include <QQmlComponent>
#include <QQuickItem>
#include <QCoreApplication>
#include <QFile>
#include <QProcess>
#include <QTimer>
#include <QElapsedTimer>
#include <QQmlContext>
#include <QFileInfo>
#include <QSaveFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusVariant>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <functional>

class PhoneFeedback : public QObject {
    Q_OBJECT
    QQmlEngine engine;
    QObject* effect=nullptr;
    QElapsedTimer monotonic;QTimer pulseClock;QString settings;QProcess silentWatch,vibrateWatch;bool silent=false,vibrateSilent=true,haveSilent=false,haveVibrate=false;
public:
    std::function<void(QJsonValue)> powerChanged;
    explicit PhoneFeedback(QString path,QObject* parent):QObject(parent),settings(path){
        monotonic.start();engine.rootContext()->setContextProperty("feedbackClock",this);
        QQmlComponent component(&engine,QUrl::fromLocalFile(QCoreApplication::applicationDirPath()+"/haptics.qml"));
        effect=component.create();
        if(effect){effect->setParent(this);effect->setProperty("systemAllowed",false);QFile file(settings);
            if(file.open(QIODevice::ReadOnly)){auto saved=QJsonDocument::fromJson(file.readAll()).object();
                if(saved["enabled"].isBool())effect->setProperty("feedbackEnabled",saved["enabled"].toBool());
                double strength=saved["strength"].toDouble(.2);effect->setProperty("strength",qBound(.05,strength,.5));}
            QFile profile(QFileInfo(settings).absolutePath()+"/purr-profile.json");
            if(profile.exists()){
                QVariant returned;QVariant value;
                if(profile.open(QIODevice::ReadOnly))value=QJsonDocument::fromJson(profile.readAll()).object().toVariantMap();
                QMetaObject::invokeMethod(effect,"loadProfile",Q_RETURN_ARG(QVariant,returned),Q_ARG(QVariant,value));
            }
        } else qWarning("Pip haptics unavailable: %s",qPrintable(component.errorString()));
        QDBusConnection::systemBus().connect("org.freedesktop.UPower","/org/freedesktop/UPower",
            "org.freedesktop.DBus.Properties","PropertiesChanged",this,SLOT(powerProperties(QString,QVariantMap,QStringList)));
        pulseClock.setInterval(5);pulseClock.setTimerType(Qt::PreciseTimer);
        connect(&pulseClock,&QTimer::timeout,this,[this]{
            if(!effect){pulseClock.stop();return;}
            QMetaObject::invokeMethod(effect,"advance");
            QVariant needed;QMetaObject::invokeMethod(effect,"needsTick",Q_RETURN_ARG(QVariant,needed));if(!needed.toBool())pulseClock.stop();
        });
        watchPolicy(&silentWatch,"com.lomiri.touch.sound","silent-mode",true);
        watchPolicy(&vibrateWatch,"com.lomiri.notifications.settings.applications","vibrate-silent-mode",false);
        refreshPower();
    }
    void watchPolicy(QProcess* monitor,QString schema,QString key,bool isSilent){
        auto apply=[this,isSilent](QByteArray bytes){
            QString value=QString::fromUtf8(bytes).trimmed();
            if(!value.endsWith("true")&&!value.endsWith("false"))return;
            if(isSilent){silent=value.endsWith("true");haveSilent=true;}else{vibrateSilent=value.endsWith("true");haveVibrate=true;}
            if(effect)effect->setProperty("systemAllowed",haveSilent&&(!silent||(haveVibrate&&vibrateSilent)));
        };
        auto* initial=new QProcess(this);
        connect(initial,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[initial,apply](int,QProcess::ExitStatus){apply(initial->readAllStandardOutput());initial->deleteLater();});
        initial->start(QCoreApplication::applicationDirPath()+"/pip-guard",QStringList{"gsettings","get",schema,key});
        connect(monitor,&QProcess::readyReadStandardOutput,this,[monitor,apply]{apply(monitor->readAllStandardOutput());});
        monitor->start(QCoreApplication::applicationDirPath()+"/pip-guard",QStringList{"gsettings","monitor",schema,key});
    }
    ~PhoneFeedback(){stop();silentWatch.terminate();vibrateWatch.terminate();silentWatch.waitForFinished(200);vibrateWatch.waitForFinished(200);delete effect;}
    void refreshPower(){
        auto message=QDBusMessage::createMethodCall("org.freedesktop.UPower","/org/freedesktop/UPower","org.freedesktop.DBus.Properties","Get");
        message<<"org.freedesktop.UPower"<<"OnBattery";
        auto* pending=new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(message,800),this);
        connect(pending,&QDBusPendingCallWatcher::finished,this,[this,pending]{
            QDBusPendingReply<QDBusVariant> reply=*pending;
            if(powerChanged)powerChanged(reply.isError()?QJsonValue():QJsonValue(!reply.value().variant().toBool()));
            pending->deleteLater();
        });
    }
    void purr(){if(effect){QMetaObject::invokeMethod(effect,"purr");pulseClock.start();}}
    void preview(int pulseMs,int intervalMs,int durationMs){if(effect){
        QMetaObject::invokeMethod(effect,"preview",Q_ARG(QVariant,pulseMs),Q_ARG(QVariant,intervalMs),Q_ARG(QVariant,durationMs));pulseClock.start();}}
    void release(){if(effect){QMetaObject::invokeMethod(effect,"release");pulseClock.start();}}
    void stop(){pulseClock.stop();if(effect)QMetaObject::invokeMethod(effect,"stop");}
    void foreground(bool active){if(effect)effect->setProperty("foreground",active);}
    Q_INVOKABLE double now() const{return monotonic.elapsed();}
    bool active() const{if(!effect)return false;QVariant mask;QMetaObject::invokeMethod(effect,"maskRemaining",Q_RETURN_ARG(QVariant,mask));return mask.toDouble()>0;}
    bool original(){
        if(!effect)return false;
        QSaveFile file(QFileInfo(settings).absolutePath()+"/purr-profile.json");
        if(!file.open(QIODevice::WriteOnly))return false;
        auto record=QJsonObject{{"version",1},{"mode","legacy"},{"profile",purrInspection()["profile"]}};
        file.setPermissions(QFile::ReadOwner|QFile::WriteOwner);
        file.write(QJsonDocument(record).toJson());if(!file.commit())return false;stop();effect->setProperty("mode","legacy");return true;
    }
    void configure(bool enabled,double strength){
        if(effect){effect->setProperty("feedbackEnabled",enabled);effect->setProperty("strength",strength);}
        if(!settings.isEmpty()){QSaveFile file(settings);if(file.open(QIODevice::WriteOnly)){
            file.write(QJsonDocument(QJsonObject{{"version",1},{"enabled",enabled},{"strength",strength}}).toJson());file.commit();}}
    }
    QJsonObject purrInspection() const{
        if(!effect)return {};
        QVariant returned;QMetaObject::invokeMethod(effect,"inspectPurr",Q_RETURN_ARG(QVariant,returned));
        return QJsonDocument::fromJson(returned.toString().toUtf8()).object();
    }
    QJsonObject status() const{
        QJsonObject value{{"available",false},{"fault",effect?"":"QtFeedback could not load"}};
        if(effect)for(const char* key:{"available","systemEnabled","systemAllowed","envelope","periodic","active","feedbackEnabled","strength","bursts","ticks","testPulseMs","testIntervalMs","fault"})
            value[key]=QJsonValue::fromVariant(effect->property(key));
        if(effect){value["active"]=active();auto inspection=purrInspection();for(auto it=inspection.begin();it!=inspection.end();++it)value[it.key()]=it.value();}
        return value;
    }
public slots:
    void powerProperties(QString interface,QVariantMap changed,QStringList invalidated){
        if(interface!="org.freedesktop.UPower")return;
        if(changed.contains("OnBattery")){if(powerChanged)powerChanged(!changed["OnBattery"].toBool());}
        else if(invalidated.contains("OnBattery"))refreshPower();
    }
};
