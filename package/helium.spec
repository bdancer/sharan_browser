%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
%global _binary_payload w6.xzdio
AutoReqProv: no

Name:       sharan-browser
Summary:    A web browser for Sailfish OS, built on Helium
Version:    %{version_}
Release:    %{release_}
# The name up to 0.23.1.1-11, when it had Helium's version number.
Provides:   helium = 0.23.1.1-12
Obsoletes:  helium
# The build for the Motorola Edge 30 Neo, up to 0.1.23. What it could do more, this one can, too.
Obsoletes:  sharan-browser-miami
License:    GPL-3.0-only AND BSD-3-Clause AND MPL-2.0
URL:        https://sailfish.bnblab.io/
%{requires}

%description
Not an official Helium build. Everything that Sailfish OS lacks is in the
package. The browser's data (~/.local/share/helium) are kept when it is removed.

%install
cp -a /work/root/. %{buildroot}/

%post
update-desktop-database -q /usr/share/applications || :
# Links from other apps open here. Up to 0.1.17 they did only because the launcher file, helium.desktop, was the
# first browser by name. This is the system's list of defaults; what the user chooses goes before it.
grep -qs '=sharan-browser\.desktop$' /usr/share/applications/mimeapps.list || printf '%%s\n' '' '[Default Applications]' \
    x-scheme-handler/http=sharan-browser.desktop x-scheme-handler/https=sharan-browser.desktop \
    text/html=sharan-browser.desktop application/xhtml+xml=sharan-browser.desktop >> /usr/share/applications/mimeapps.list || :

%postun
update-desktop-database -q /usr/share/applications || :
# Only when it is removed, not for an update.
if [ "$1" = 0 ]; then
    sed -i '/=sharan-browser\.desktop$/d' /usr/share/applications/mimeapps.list 2> /dev/null
    grep -qs = /usr/share/applications/mimeapps.list || rm -f /usr/share/applications/mimeapps.list
fi

%files
%defattr(-,root,root,-)
/usr/lib/helium
/usr/bin/helium
/usr/share/applications/sharan-browser.desktop
/etc/sailjail/permissions/sharan-browser.profile
/usr/share/icons/hicolor/*/apps/sharan-browser.png
# Sizes that Sailfish has no folder for.
%dir /usr/share/icons/hicolor/108x108
%dir /usr/share/icons/hicolor/108x108/apps
%dir /usr/share/icons/hicolor/172x172
%dir /usr/share/icons/hicolor/172x172/apps
