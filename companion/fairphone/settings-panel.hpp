#pragma once
#include "feedback-bridge.hpp"
#include <QQuickPaintedItem>
#include <QPainter>
#include <QJsonArray>
#include <functional>
#include <chrono>
#include <cmath>

// Foreground controls are application preferences, never character memories.
class SettingsPanel : public QQuickPaintedItem {
    QString path, error;
    bool vision=false, acoustic=false, vocal=false, opened=false, independent=true;
    double vocalVolume=.2;
    double revealedUntil=0;
    QString paintedState;
    static double clock(){return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();}
    QRectF panel() const {return QRectF(width()*.07,std::max(58.,height()*.12),width()*.86,width()*.86*670/480.);}
    QRectF gear() const {double s=width()/480.;return QRectF(width()-66*s,height()-68*s,50*s,50*s);}
public:
    PhoneFeedback* feedback=nullptr;
    std::function<void(bool)> changed;
    std::function<void(bool)> acousticChanged;
    std::function<void(bool,double)> vocalChanged;
    std::function<void(bool)> independentChanged;
    std::function<QJsonObject()> cameraState, detectorState, acousticState;
    explicit SettingsPanel(QString file,QQuickItem* parent):QQuickPaintedItem(parent),path(file){
        setZ(6);setFillColor(Qt::transparent);setOpaquePainting(false);
        QFile input(path);
        if(input.exists()){
            if(input.open(QIODevice::ReadOnly)){
                QJsonParseError parse;
                auto record=QJsonDocument::fromJson(input.read(4097),&parse);
                if(parse.error==QJsonParseError::NoError && record.isObject() &&
                   record.object()["version"].toInt()==1 && record.object()["passive_vision"].isBool() &&
                   (record.object()["passive_acoustic"].isUndefined()||record.object()["passive_acoustic"].isBool())){
                    auto values=record.object();
                    if(!values.contains("independent_enabled"))independent=true;
                    else if(values.value("independent_enabled").isBool())independent=values.value("independent_enabled").toBool();
                    else {independent=false;error="Activity settings could not be read; play is off.";}
                    vision=values["passive_vision"].toBool();acoustic=values["passive_acoustic"].toBool();
                    // Version-one perception preferences remain valid with voice off.
                    bool validEnabled=values["vocal_enabled"].isUndefined()||values["vocal_enabled"].isBool();
                    bool validVolume=values["vocal_volume"].isUndefined()||(values["vocal_volume"].isDouble()&&
                        std::isfinite(values["vocal_volume"].toDouble())&&values["vocal_volume"].toDouble()>=0&&values["vocal_volume"].toDouble()<=.5);
                    if(validEnabled&&validVolume){vocal=values["vocal_enabled"].toBool();vocalVolume=values["vocal_volume"].toDouble(.2);}
                    else error="Voice settings could not be read; voice is off.";
                }
                else error="Settings could not be read; vision is off.";
            }else error="Settings could not be read; vision is off.";
        }
        auto* timer=new QTimer(this);timer->setInterval(250);
        connect(timer,&QTimer::timeout,this,[this]{
            auto camera=cameraState?cameraState():QJsonObject();
            auto detector=detectorState?detectorState():QJsonObject();
            auto sound=acousticState?acousticState():QJsonObject();
            QJsonObject visible{{"gear",gearVisible()},{"open",opened},{"camera",camera["active"]},{"microphone",sound["active"]}};
            if(opened){visible["vision"]=vision;visible["error"]=error;visible["camera_ready"]=camera["ready"];
                visible["detector"]=detector["available"];visible["reason"]=detector["reason"];visible["acoustic"]=acoustic;visible["sound_reason"]=sound["reason"];visible["vocal"]=vocal;visible["volume"]=vocalVolume;visible["independent"]=independent;}
            QString state=QString::fromUtf8(QJsonDocument(visible).toJson(QJsonDocument::Compact));
            if(state!=paintedState){paintedState=state;update();}
        });timer->start();
    }
    bool enabled() const{return vision;}
    bool acousticEnabled() const{return acoustic;}
    bool vocalEnabled() const{return vocal;}
    bool independentEnabled() const{return independent;}
    double vocalGain() const{return vocalVolume;}
    bool isOpen() const{return opened;}
    bool gearVisible() const{return opened||clock()<revealedUntil;}
    void reveal(){bool visible=gearVisible();revealedUntil=clock()+8;if(!visible)update();}
    void open(){opened=true;reveal();update();}
    void close(){opened=false;reveal();update();}
    void background(){opened=false;revealedUntil=0;update();}
    bool configure(bool enabled){return configurePreferences(enabled,acoustic);}
    bool configureAcoustic(bool enabled){return configurePreferences(vision,enabled);}
    bool configureVocal(bool enabled,double volume){return configurePreferences(vision,acoustic,enabled,volume);}
    bool configureIndependent(bool enabled){return configurePreferences(vision,acoustic,vocal,vocalVolume,enabled);}
    bool configurePreferences(bool enabled,bool sound){return configurePreferences(enabled,sound,vocal,vocalVolume);}
    bool configurePreferences(bool enabled,bool sound,bool calls,double volume){
        return configurePreferences(enabled,sound,calls,volume,independent);
    }
    bool configurePreferences(bool enabled,bool sound,bool calls,double volume,bool activities){
        if(!std::isfinite(volume)||volume<0||volume>.5){error="Invalid voice volume.";update();return false;}
        // Stopping capture must never depend on storage availability.
        if(!enabled){vision=false;if(changed)changed(false);update();}
        if(!sound){acoustic=false;if(acousticChanged)acousticChanged(false);update();}
        // Muting is immediate even when storage is unavailable.
        if(!calls||volume==0){vocal=calls;vocalVolume=volume;if(vocalChanged)vocalChanged(calls,volume);update();}
        if(!activities){independent=false;if(independentChanged)independentChanged(false);update();}
        QSaveFile output(path);
        if(!output.open(QIODevice::WriteOnly)) {error="Could not save settings.";update();return false;}
        output.setPermissions(QFile::ReadOwner|QFile::WriteOwner);
        auto data=QJsonDocument(QJsonObject{{"version",1},{"passive_vision",enabled},{"passive_acoustic",sound},{"vocal_enabled",calls},{"vocal_volume",volume},{"independent_enabled",activities}}).toJson();
        if(output.write(data)!=data.size()||!output.commit()){error="Could not save settings.";update();return false;}
        vision=enabled;acoustic=sound;vocal=calls;vocalVolume=volume;independent=activities;error.clear();
        if(enabled&&changed)changed(true);
        if(sound&&acousticChanged)acousticChanged(true);
        if(calls&&volume>0&&vocalChanged)vocalChanged(calls,volume);
        if(activities&&independentChanged)independentChanged(true);
        update();return true;
    }
    QJsonObject status() const {
        auto g=gear(),p=panel();
        return {{"passive_vision",vision},{"passive_acoustic",acoustic},{"vocal_enabled",vocal},{"vocal_volume",vocalVolume},{"independent_enabled",independent},{"open",opened},{"gear_visible",gearVisible()},
                {"error",error},{"gear_bounds",QJsonArray{g.x(),g.y(),g.width(),g.height()}},
                {"panel_bounds",QJsonArray{p.x(),p.y(),p.width(),p.height()}}};
    }
    bool press(QPointF point){
        bool visible=gearVisible();reveal();
        if(!opened){if(visible&&gear().contains(point)){open();return true;}return false;}
        auto bounds=panel();
        if(!bounds.contains(point)){close();return true;}
        auto p=(point-bounds.topLeft())/(bounds.width()/480.);
        if(p.x()>420&&p.y()<65){close();return true;}
        if(QRectF(20,78,440,64).contains(p))configure(!vision);
        if(QRectF(20,184,440,64).contains(p))configureAcoustic(!acoustic);
        if(QRectF(20,290,440,64).contains(p))configureVocal(!vocal,vocalVolume);
        if(QRectF(200,364,260,35).contains(p)){
            double levels[]={.1,.2,.35};int index=int((p.x()-200)/(260./3));
            if(index>=0&&index<3)configureVocal(vocal,levels[index]);
        }
        if(QRectF(20,405,440,64).contains(p))configureIndependent(!independent);
        if(feedback&&p.y()>=531&&p.y()<579){
            auto h=feedback->status();bool tuned=h["mode"].toString()=="breathing";
            int count=tuned?3:4,index=int((p.x()-20)/(440./count));
            if(p.x()>=20&&p.x()<460&&index>=0&&index<count){
                if(tuned&&index==2){if(!feedback->original())error="Could not restore original purr.";}
                else {double levels[]={.2,.2,.32,.45};feedback->configure(index>0,tuned?h["strength"].toDouble(.2):levels[index]);}
            }
        }
        update();return true;
    }
    void paint(QPainter* p) override {
        p->setRenderHint(QPainter::Antialiasing);
        auto camera=cameraState?cameraState():QJsonObject();
        if(camera["active"].toBool()){
            p->save();p->scale(width()/480.,width()/480.);
            p->setPen(Qt::NoPen);p->setBrush(QColor("#63e5b1"));p->drawEllipse(QPointF(21,35),5,5);
            QFont f=p->font();f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#9cc5b5"));
            p->drawText(QRectF(34,23,210,24),Qt::AlignVCenter,"Camera awareness");
            p->restore();
        }
        auto sound=acousticState?acousticState():QJsonObject();
        if(sound["active"].toBool()){
            p->save();p->scale(width()/480.,width()/480.);p->setPen(Qt::NoPen);p->setBrush(QColor("#e6c77a"));
            p->drawEllipse(QPointF(21,58),5,5);QFont f=p->font();f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#d1c6a3"));
            p->drawText(QRectF(34,46,210,24),Qt::AlignVCenter,"Sound awareness");p->restore();
        }
        if(gearVisible()){
            auto g=gear();p->setPen(QPen(QColor("#52767a"),1.2));p->setBrush(QColor("#0b2228"));p->drawRoundedRect(g,18,18);
            auto c=g.center();double s=width()/480.;p->setPen(QPen(QColor("#b9d9d7"),2*s));
            for(int i=0;i<8;++i){p->save();p->translate(c);p->rotate(i*45);p->drawLine(QPointF(0,-10*s),QPointF(0,-14*s));p->restore();}
            p->setBrush(Qt::NoBrush);p->drawEllipse(c,9*s,9*s);p->drawEllipse(c,3*s,3*s);
        }
        if(!opened)return;
        auto bounds=panel();p->save();p->translate(bounds.topLeft());p->scale(bounds.width()/480.,bounds.width()/480.);
        p->setPen(QPen(QColor("#587f83"),1.2));p->setBrush(QColor("#0a1d22"));p->drawRoundedRect(QRectF(1,1,478,650),25,25);
        p->drawEllipse(QPointF(270,660),8,8);
        QFont f=p->font();f.setPixelSize(23);p->setFont(f);p->setPen(QColor("#effffb"));
        p->drawText(QRectF(24,18,400,42),Qt::AlignVCenter,"Pip settings");p->drawText(QRectF(425,15,40,40),Qt::AlignCenter,"×");
        p->setBrush(QColor("#123039"));p->setPen(Qt::NoPen);p->drawRoundedRect(QRectF(20,78,440,64),16,16);
        f.setPixelSize(19);p->setFont(f);p->setPen(QColor("#d8f6ee"));p->drawText(QRectF(35,87,300,26),Qt::AlignVCenter,"Passive vision");
        p->setPen(QColor(vision?"#63e5b1":"#99afb1"));p->drawText(QRectF(365,88,75,25),Qt::AlignCenter,vision?"On":"Off");
        f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#9fbabc"));
        p->drawText(QRectF(35,113,380,22),Qt::AlignVCenter,"Faces and hands, without identifying people");
        auto detector=detectorState?detectorState():QJsonObject();
        QString label=!vision?"Camera is off":camera["active"].toBool()?"Camera on while Pip is in the foreground":"Camera paused or unavailable";
        if(vision&&detector.contains("available")&&!detector["available"].toBool())label=detector["reason"].toString("Visual detection is unavailable");
        p->drawText(QRectF(25,148,430,31),Qt::TextWordWrap,label.left(120));
        p->setBrush(QColor("#123039"));p->setPen(Qt::NoPen);p->drawRoundedRect(QRectF(20,184,440,64),16,16);
        f.setPixelSize(19);p->setFont(f);p->setPen(QColor("#d8f6ee"));p->drawText(QRectF(35,193,300,26),Qt::AlignVCenter,"Sound awareness");
        p->setPen(QColor(acoustic?"#e6c77a":"#99afb1"));p->drawText(QRectF(365,194,75,25),Qt::AlignCenter,acoustic?"On":"Off");
        f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#9fbabc"));p->drawText(QRectF(35,219,380,22),Qt::AlignVCenter,"Experimental · no speech recognition");
        QString soundLabel=!acoustic?"Microphone is off for sound awareness":sound["active"].toBool()?"Listening for changes in nearby sounds":sound["reason"].toString("Sound awareness is paused");
        p->drawText(QRectF(25,254,430,31),Qt::TextWordWrap,soundLabel.left(120));
        p->setBrush(QColor("#123039"));p->setPen(Qt::NoPen);p->drawRoundedRect(QRectF(20,290,440,64),16,16);
        f.setPixelSize(19);p->setFont(f);p->setPen(QColor("#d8f6ee"));p->drawText(QRectF(35,299,300,26),Qt::AlignVCenter,"Voice · experimental");
        p->setPen(QColor(vocal?"#63e5b1":"#99afb1"));p->drawText(QRectF(365,300,75,25),Qt::AlignCenter,vocal?"On":"Off");
        f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#9fbabc"));p->drawText(QRectF(35,325,390,22),Qt::AlignVCenter,"Local utterances; conversations still speak");
        p->drawText(QRectF(25,365,170,32),Qt::AlignVCenter,"Voice volume");
        QStringList volumes={"Low","Gentle","Clear"};double levels[]={.1,.2,.35};
        int nearest=0;for(int i=1;i<3;++i)if(std::abs(vocalVolume-levels[i])<std::abs(vocalVolume-levels[nearest]))nearest=i;
        for(int i=0;i<3;++i){double x=200+i*260./3;
            p->setBrush(QColor(i==nearest?"#20504f":"#102a31"));p->setPen(QPen(QColor("#426166"),1));p->drawRoundedRect(QRectF(x,364,260./3-5,35),10,10);
            p->setPen(QColor("#c0dfdc"));p->drawText(QRectF(x,364,260./3-5,35),Qt::AlignCenter,volumes[i]);}
        p->setBrush(QColor("#123039"));p->setPen(Qt::NoPen);p->drawRoundedRect(QRectF(20,405,440,64),16,16);
        f.setPixelSize(19);p->setFont(f);p->setPen(QColor("#d8f6ee"));p->drawText(QRectF(35,414,310,26),Qt::AlignVCenter,"Independent play");
        p->setPen(QColor(independent?"#63e5b1":"#99afb1"));p->drawText(QRectF(365,415,75,25),Qt::AlignCenter,independent?"On":"Off");
        f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#9fbabc"));p->drawText(QRectF(35,440,390,22),Qt::AlignVCenter,"Occasional play; Pip rests during Quiet");
        f.setPixelSize(18);p->setFont(f);p->setPen(QColor("#d8f6ee"));p->drawText(QRectF(25,493,430,32),Qt::AlignVCenter,"Purr");
        auto h=feedback?feedback->status():QJsonObject();bool tuned=h["mode"].toString()=="breathing";
        QStringList labels=tuned?QStringList{"Off","On · tuned","Original"}:QStringList{"Off","Soft","Medium","Firm"};
        double cell=440./labels.size();
        for(int i=0;i<labels.size();++i){
            bool selected=!h["feedbackEnabled"].toBool()?i==0:tuned?i==1:i==(h["strength"].toDouble()<.26?1:h["strength"].toDouble()<.39?2:3);
            p->setBrush(QColor(selected?"#20504f":"#102a31"));p->setPen(QPen(QColor("#426166"),1));p->drawRoundedRect(QRectF(20+i*cell,531,cell-5,48),12,12);
            f.setPixelSize(15);p->setFont(f);p->setPen(QColor("#c0dfdc"));p->drawText(QRectF(20+i*cell,531,cell-5,48),Qt::AlignCenter,labels[i]);
        }
        f.setPixelSize(13);p->setFont(f);p->setPen(QColor("#9fbabc"));
        p->drawText(QRectF(25,593,430,42),Qt::TextWordWrap,error.isEmpty()?"Preferences are remembered. Camera observations can inform conversations.":error);
        p->restore();
    }
};
