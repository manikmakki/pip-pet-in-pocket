import QtQuick 2.12
import QtQuick.Controls 2.12

Item {
    id: root
    property string label: ""
    property string unit: ""
    property real number: 0
    property real minimum: 0
    property real maximum: 100
    property real increment: 1
    property int decimals: 0
    signal edited(real next)
    implicitHeight: 73
    Text { x:0; y:0; width:parent.width-110; text:root.label; color:root.enabled?"#e9eee9":"#7a888e"; font.pixelSize:15 }
    Text { anchors.right:parent.right; y:0; text:root.number.toFixed(root.decimals)+root.unit; color:"#f4c77f"; font.pixelSize:15 }
    Button { x:0; y:24; width:42; height:38; text:"−"; onClicked:root.edited(Math.max(root.minimum,root.number-root.increment)) }
    Slider {
        objectName:root.objectName+"-slider"
        x:50; y:24; width:parent.width-100; height:38
        from:root.minimum; to:root.maximum; stepSize:root.increment; value:root.number
        onMoved:root.edited(value)
    }
    Button { objectName:root.objectName+"-plus"; anchors.right:parent.right; y:24; width:42; height:38; text:"+"; onClicked:root.edited(Math.min(root.maximum,root.number+root.increment)) }
}
