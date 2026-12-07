import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as Plasma5Support

PlasmoidItem {
    id: root

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground

    implicitWidth: 160
    implicitHeight: 160

    Layout.minimumWidth: 48
    Layout.minimumHeight: 48

    Plasma5Support.DataSource {
        id: applicationLauncher

        engine: "executable"
        connectedSources: []

        onNewData: function(sourceName, data) {
            if (data["exit code"] !== 0) {
                console.warn(
                    "CYBERLINK launch failed:",
                    data["stderr"]
                )
            }

            disconnectSource(sourceName)
        }
    }

    preferredRepresentation: fullRepresentation

    fullRepresentation: Item {
        id: surface

        property real angle: 0

        Image {
            id: logo

            anchors.centerIn: parent

            width: Math.min(
                parent.width,
                parent.height
            ) * 0.82

            height: width

            source: "../images/cyberlink.png"

            fillMode: Image.PreserveAspectFit

            smooth: true
            mipmap: true

            transform: Rotation {
                origin.x: logo.width / 2
                origin.y: logo.height / 2

                axis.x: 0
                axis.y: 1
                axis.z: 0

                angle: surface.angle
            }
        }

        MultiEffect {
            anchors.fill: logo
            source: logo

            shadowEnabled: hover.containsMouse
            shadowColor: "#00FFFF"
            shadowBlur: 0.8
            shadowOpacity: 0.9
            shadowHorizontalOffset: 0
            shadowVerticalOffset: 0

            visible: hover.containsMouse

            transform: Rotation {
                origin.x: logo.width / 2
                origin.y: logo.height / 2

                axis.x: 0
                axis.y: 1
                axis.z: 0

                angle: surface.angle
            }
        }

        NumberAnimation {
            id: rotation

            target: surface
            property: "angle"

            from: 0
            to: 360

            duration: 4000

            loops: Animation.Infinite
        }

        MouseArea {
            id: hover

            anchors.fill: parent

            hoverEnabled: true

            cursorShape: Qt.PointingHandCursor

            onEntered: {
                surface.angle = 0
                rotation.start()
            }

            onExited: {
                rotation.stop()
                surface.angle = 0
            }

            onClicked: {
                applicationLauncher.connectSource(
                    "/bin/gtk-launch org.mixu.cyberlink"
                )
            }
        }
    }
}
