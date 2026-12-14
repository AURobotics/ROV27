import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ApplicationWindow {
    id: window
    visible: true
    width: 1200
    height: 760
    minimumWidth: 900
    minimumHeight: 600
    title: "ROV Station"
    color: '#0e1832'

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
                Layout.preferredWidth: 70
                Layout.fillHeight: true
                color: '#0e1832'
                ColumnLayout {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: 10
                    spacing: 8
                    TabButton {
                    
                        contentItem: Image {
                            source: pages.currentIndex === 0 ? "./icons/monitoringopen.svg" : "./icons/monitoring.svg"
                            sourceSize.width: 26
                            sourceSize.height: 26
                            fillMode: Image.PreserveAspectFit
                        
                        }
                        background: Rectangle {
                            radius: 4
                            color: '#0e1832'
                            border.width: 2
                            border.color: '#334155'
                        }
                        Layout.fillWidth: true
                        onClicked: {
                            pages.currentIndex = 0
                        }
                    }
                    TabButton {
                        Layout.fillWidth: true
                        contentItem: Image {
                            source: pages.currentIndex === 1 ?  "./icons/houseopen.svg" : "./icons/house.svg"
                            sourceSize.width: 26
                            sourceSize.height: 26
                            fillMode: Image.PreserveAspectFit
                        }
                        background: Rectangle {
                            radius: 4
                            color:'#0e1832'
                            border.width: 2
                            border.color: '#334155'
                        }
                        onClicked: {
                            pages.currentIndex = 1
                        }
                    }
                    TabButton {
                        contentItem: Image {
                            source: pages.currentIndex === 2 ? "./icons/settingsopen.svg" : "./icons/settings.svg"
                            sourceSize.width: 26
                            sourceSize.height: 26
                            fillMode: Image.PreserveAspectFit
                        }
                        background: Rectangle {
                            radius: 4
                            color:  '#0e1832'
                            border.width: 2
                            border.color: '#334155'
                        }
                        Layout.fillWidth: true
                        onClicked: {
                            pages.currentIndex = 2
                        }
                    }
                }
            }

        Rectangle {
            Layout.fillHeight: true
            width: 1
            color: "#1F2937"
        }

        StackLayout {
                id: pages
                Layout.fillWidth: true
                Layout.fillHeight: true
            Item{
                CameraPanel {
                    anchors.fill: parent
                    // Replica of cameras, colors to differentiate them
                    Rectangle{
                        color: "blue"
                        anchors.fill: parent
                    }
                    Rectangle{
                        color: "yellow"
                        anchors.fill: parent
                    }
                    Rectangle{
                        color: "black"
                        anchors.fill: parent
                    }
                    Rectangle{
                        color: "red"
                        anchors.fill: parent
                    }
                    Rectangle{
                        color: "cyan"
                        anchors.fill: parent
                    }
                }
            }

            Item {
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 24
                    radius: 16
                    color: "#0B1120"
                    border.color: "#263244"

                    Label {
                        anchors.centerIn: parent
                        text: "Monitoring page"
                        color: "#F8FAFC"
                        font.pixelSize: 26
                        font.bold: true
                    }
                }
            }
            Item {
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 24
                    radius: 16
                    color:"#0B1120"
                    border.color: "#263244"

                    Label {
                        anchors.centerIn: parent
                        text: "Settings page"
                        color: "#F8FAFC"
                        font.pixelSize: 26
                        font.bold: true
                    }
                }
            }
        }
    }
    footer : ToolBar {
            height: 30
            background: Rectangle {
                color: "#111827"
                border.color: "#1F2937"
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 20
                anchors.rightMargin: 20
                spacing: 24

                Label {
                    text: "2027 ROV Station"
                    color: "#94A3B8"
                    font.pixelSize: 12
                    font.bold: true
                }
            }
        }
}
