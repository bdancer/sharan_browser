# Goes to /etc/sailjail/permissions: what the browser needs besides the permissions in its .desktop file.
# The jail finds it by the name of that file.

# Chromium shuts its websites and helpers into an empty folder with chroot, each in a user namespace of its own. The
# jail's filter of system calls forbids that one call. All the others that it forbids stay forbidden.
seccomp !chroot

# The browser's data, and the certificates that were added to it.
mkdir ${HOME}/.local/share/helium
whitelist ${HOME}/.local/share/helium
noblacklist ${HOME}/.local/share/pki
mkdir ${HOME}/.local/share/pki
whitelist ${HOME}/.local/share/pki

# To be sent to a website, not to be changed. Pictures come from there only, also those of the camera.
read-only ${HOME}/Pictures
read-only ${HOME}/Videos
read-only ${HOME}/android_storage/Pictures
read-only ${HOME}/android_storage/DCIM
read-only ${HOME}/android_storage/Movies

# The phone's fonts, and whether its home screen gives a window the whole screen.
whitelist /usr/share/lipstick-jolla-home-qt5/home/fonts
whitelist /usr/share/sharan-home/fonts
whitelist /usr/share/lipstick-jolla-home-qt5/windowwrappers

# What the launcher uses (unshare: whether the kernel has user namespaces), and dconf for the colors of the home screen.
noblacklist ${PATH}/busybox
noblacklist ${PATH}/dbus-send
private-bin busybox,chmod,dbus-send,dconf,dirname,env,flock,grep,id,mkdir,mv,readlink,rm,sh,sleep,unshare

# Telephone numbers, mail addresses and downloaded files open in the phone's other apps.
dbus-user.call org.sailfishos.fileservice=org.sailfishos.fileservice.openUrl@/
# The camera in the file chooser.
dbus-user.call local.Camera=local.Camera.Show@/
dbus-user.call com.jolla.camera=com.jolla.camera.ui.showViewfinder@/
