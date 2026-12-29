# Data handling

EX30 Driver Display uses Bluetooth for a local connection to the selected display. The app reads the vehicle signals listed in the property catalog and sends current readings to the paired Pi. Neither endpoint records a trip history. [Vehicle signals](properties.md)

The head unit calculates distance, elapsed time and net energy in memory. It sends the finished summary to the Pi in Park and clears it on departure, plug-in or screen sleep.

App uptime and pause counters live in memory on the head unit and reset with the app process. The Android and Pi startup logs record timing milestones without the vehicle readings. Android also logs the center screen state when Bluetooth connects.

The optional **Vehicle report** under **More info** stays on the head unit. Its QR codes include app and Android API versions, visible property IDs, driving state permission status and observed automation levels. They also show local times and center screen states for up to three recent disconnects and reconnects, plus up to ten recent ignition states. These observations clear when the app process ends. The app never sends the report to the Pi or a server. You choose whether to share the codes.

The Android app stores the selected Pi’s Bluetooth address in its private preferences. The Pi stores the selected car’s Bluetooth address in its service state directory. Android and BlueZ retain their own pairing keys. You can [clear the saved car](../../docs/display-help.md#clear-the-saved-car).
