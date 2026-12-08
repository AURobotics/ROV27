import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: panel

    property int visibleCount: 5
    property bool ready: false
    property Item dropTarget: null

    readonly property int maxFeeds: 5
    default property list<Item> feeds

    function setSlotEnabled(index, value) {
        const slot = repeater.itemAt(index)
        if (!slot || slot.isEnabled === value) return
        slot.isEnabled = value
        visibleCount += value ? 1 : -1
    }

    function settleZ() {
        settleTimer.restart()
    }

    function swapCards(slotA, slotB) {
        if (!slotA || !slotB || slotA === slotB) return false

        const cardA = slotA.card
        const cardB = slotB.card

        const posA = cardA.mapToItem(grid, 0, 0)
        const posB = cardB.mapToItem(grid, 0, 0)

        cardA.animateMove = false
        cardB.animateMove = false

        cardA.parent = slotB
        cardB.parent = slotA
        slotA.card = cardB
        slotB.card = cardA
        slotA.z = 10
        slotB.z = 10

        const offA = slotB.mapFromItem(grid, posA.x, posA.y)
        const offB = slotA.mapFromItem(grid, posB.x, posB.y)
        cardA.x = offA.x
        cardA.y = offA.y
        cardB.x = offB.x
        cardB.y = offB.y

        cardA.animateMove = true
        cardB.animateMove = true
        cardA.x = 0
        cardA.y = 0
        cardB.x = 0
        cardB.y = 0
        return true
    }

    Timer {
        id: settleTimer
        interval: 320
        onTriggered: {
            for (let i = 0; i < repeater.count; ++i) {
                const s = repeater.itemAt(i)
                if (s) s.z = 0
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 12

        Row {
            spacing: 8
            Repeater {
                model: maxFeeds
                Button {
                    id: slotButton
                    required property int index
                    text: "Slot " + (index + 1)
                    checkable: true
                    checked: true
                    onToggled: panel.setSlotEnabled(index, checked)

                    implicitWidth: 84

                    background: Rectangle {
                        radius: 6
                        color: slotButton.checked
                               ? (slotButton.down ? "#0284c7" : "#0ea5e9")   // enabled: bright blue
                               : (slotButton.down ? "#450a0a" : "#1f1315")   // disabled: dark red
                        border.width: 2
                        border.color: slotButton.checked ? "#7dd3fc" : "#ef4444"
                        Behavior on color { ColorAnimation { duration: 150 } }
                    }

                    contentItem: Text {
                        text: slotButton.text
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        font.bold: true
                        font.strikeout: !slotButton.checked
                        color: slotButton.checked ? "white" : "#fca5a5"
                    }
                }
            }
        }

        GridLayout {
            id: grid
            Layout.fillWidth: true
            Layout.fillHeight: true
            rowSpacing: 12
            columnSpacing: 12
            columns: panel.visibleCount <= 1 ? 1 : (panel.visibleCount === 2 || panel.visibleCount === 4 ? 2 : 3)

            Repeater {
                id: repeater
                model: maxFeeds

                DropArea {
                    id: slot
                    required property int index
                    property bool isEnabled: true
                    property Item card: cameraCard

                    visible: isEnabled
                    enabled: isEnabled
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    Behavior on x { enabled: panel.ready; NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                    Behavior on y { enabled: panel.ready; NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                    Behavior on width { enabled: panel.ready; NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                    Behavior on height { enabled: panel.ready; NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }

                    Rectangle {
                        anchors.fill: parent
                        radius: 8
                        color: "#0f172a"
                        border.width: 2
                        border.color: slot.containsDrag ? "#38bdf8" : "#1e293b"
                    }

                    Rectangle {
                        id: cameraCard

                        readonly property int cameraIndex: slot.index
                        property var hoveredSlot: null
                        property bool animateMove: false

                        Component.onCompleted: {
                            const feed = panel.feeds[slot.index]
                            if (!feed) return
                            feed.parent = feedArea
                            feed.anchors.fill = feedArea
                        }

                        readonly property bool isDropTarget: panel.dropTarget === parent

                        width: parent.width
                        height: parent.height
                        radius: 8
                        color: isDropTarget ? "#422006" : (dragHandler.active ? "#0c4a6e" : "#1e293b")
                        border.width: (isDropTarget || dragHandler.active) ? 4 : 2
                        border.color: isDropTarget ? "#f59e0b" : (dragHandler.active ? "#38bdf8" : "#334155")
                        opacity: dragHandler.active ? 0.85 : 1

                        Behavior on x { enabled: cameraCard.animateMove; NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                        Behavior on y { enabled: cameraCard.animateMove; NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }

                        Drag.active: dragHandler.active
                        Drag.dragType: Drag.Internal
                        Drag.hotSpot: Qt.point(width / 2, height / 2)
                        Drag.onTargetChanged: {
                            if (!Drag.active) return
                            hoveredSlot = Drag.target
                            panel.dropTarget = (Drag.target && Drag.target !== cameraCard.parent) ? Drag.target : null
                        }

                        DragHandler {
                            id: dragHandler
                            target: cameraCard
                            onActiveChanged: {
                                if (active) {
                                    cameraCard.animateMove = false
                                    cameraCard.parent.z = 10
                                    return
                                }
                                panel.dropTarget = null
                                const swapped = panel.swapCards(cameraCard.parent, cameraCard.hoveredSlot)
                                if (!swapped) {
                                    cameraCard.animateMove = true
                                    cameraCard.x = 0
                                    cameraCard.y = 0
                                }
                                cameraCard.hoveredSlot = null
                                panel.settleZ()
                            }
                        }

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 10
                            spacing: 8

                            Label {
                                text: "Camera " + (cameraCard.cameraIndex + 1)
                                color: "white"
                                font.bold: true
                            }

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                radius: 6
                                color: "#0f172a"

                                Item {
                                    id: feedArea
                                    anchors.fill: parent
                                    anchors.margins: 2
                                    clip: true
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
