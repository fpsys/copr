Name:           kiri
Version:        1.3
Release:        %autorelease
Summary:        Scrollable tiling window management for KDE Plasma

License:        GPL-3.0-or-later
URL:            https://github.com/SeniorMatt/kiri
Source0:        https://github.com/SeniorMatt/kiri/releases/download/v1.3/kiri_1_3.tar.gz
# SHA-256 published by the GitHub Release API for kiri_1_1.tar.gz.
%global _vpath_srcdir effect-cpp

BuildRequires:  cmake
BuildRequires:  gcc-c++
BuildRequires:  extra-cmake-modules
BuildRequires:  kwin-devel >= 6.7.0
BuildRequires:  kdecoration-devel
BuildRequires:  kf6-kconfig-devel
BuildRequires:  kf6-kcoreaddons-devel
BuildRequires:  kf6-kcmutils-devel
BuildRequires:  kf6-kconfigwidgets-devel
BuildRequires:  kf6-kglobalaccel-devel
BuildRequires:  kf6-kxmlgui-devel
BuildRequires:  libepoxy-devel
BuildRequires:  libdrm-devel
BuildRequires:  qt6-qtbase-devel
BuildRequires:  qt6-qtdeclarative-devel
BuildRequires:  qt6-qttools-devel

# Kiri's native effects are KWin plugins and must match the installed KWin ABI.
Requires:       kwin-common >= 6.7.0
Requires:       kwin-libs >= 6.7.0
Requires:       kf6-kconfig
Requires:       kf6-kpackage
Requires:       qt6-qttools

%description
Kiri is a KWin script for scrollable, niri-style tiling on KDE Plasma. This
package installs the KWin script system-wide, builds and installs Kiri's
native KWin effects and System Settings module against the target Fedora
KWin build, and provides the kiri-mode command for switching between Kiri
and the regular Plasma window-management mode.

%prep
echo '9f9214e60873b9bd29643751923b8b21cecd3bca4aced6d5b1c88d629edfd129  %{SOURCE0}' | sha256sum --check --status
%autosetup -n kiri_1_3

%build
%cmake \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=%{_prefix} \
    -DKDE_INSTALL_QTPLUGINDIR=%{_libdir}/qt6/plugins
%cmake_build

%install
%cmake_install

# KWin discovers system-wide KWin scripts under %{_datadir}/kwin/scripts.
install -d %{buildroot}%{_datadir}/kwin/scripts/kiri
cp -a package/. %{buildroot}%{_datadir}/kwin/scripts/kiri/

install -Dpm0755 kiri-mode %{buildroot}%{_bindir}/kiri-mode
install -Dpm0755 kiri-update %{buildroot}%{_bindir}/kiri-update
install -Dpm0755 niri2kiri.py %{buildroot}%{_bindir}/niri2kiri
install -Dpm0644 LICENSE %{buildroot}%{_licensedir}/%{name}/LICENSE

# Man pages.
install -d %{buildroot}%{_mandir}/man1
install -Dpm0644 man/kiri-mode.1 %{buildroot}%{_mandir}/man1/kiri-mode.1
install -Dpm0644 man/kiri-update.1 %{buildroot}%{_mandir}/man1/kiri-update.1
install -Dpm0644 man/niri2kiri.1 %{buildroot}%{_mandir}/man1/niri2kiri.1

# Systemd units for the daily update check and KWin rebuild.
install -d %{buildroot}%{_unitdir}
install -Dpm0644 systemd/kiri-update.service %{buildroot}%{_unitdir}/kiri-update.service
install -Dpm0644 systemd/kiri-update.timer %{buildroot}%{_unitdir}/kiri-update.timer
install -Dpm0644 systemd/kiri-update-login.service %{buildroot}%{_unitdir}/kiri-update-login.service
install -Dpm0644 systemd/kiri-update-kwin.service %{buildroot}%{_unitdir}/kiri-update-kwin.service

# System-wide shortcut entry. Users can change the accelerator in System Settings.
install -Dpm0644 /dev/null %{buildroot}%{_datadir}/applications/kiri-mode.desktop
cat > %{buildroot}%{_datadir}/applications/kiri-mode.desktop <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Switch Kiri / Plasma
Comment=Switch between Kiri mode and Plasma mode
Icon=preferences-system-windows
Exec=/usr/bin/kiri-mode toggle
Terminal=false
StartupNotify=false
Categories=Utility;
X-KDE-GlobalAccel-CommandShortcut=true
X-KDE-Shortcuts=Meta+Ctrl+Shift+K
DESKTOP

%check
# Ensure the complete native plugin set and KWin script were staged.
test -s %{buildroot}%{_datadir}/kwin/scripts/kiri/metadata.json
test -x %{buildroot}%{_bindir}/kiri-mode
test -x %{buildroot}%{_bindir}/kiri-update
test -x %{buildroot}%{_bindir}/niri2kiri
test -s %{buildroot}%{_mandir}/man1/kiri-mode.1
test -s %{buildroot}%{_mandir}/man1/kiri-update.1
test -s %{buildroot}%{_mandir}/man1/niri2kiri.1
test -s %{buildroot}%{_unitdir}/kiri-update.service
test -s %{buildroot}%{_unitdir}/kiri-update.timer
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_decorations.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_desktop_switch.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_mirror.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_motion.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_overview.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_swipe.so

%files
%{_bindir}/kiri-mode
%{_bindir}/kiri-update
%{_bindir}/niri2kiri
%{_datadir}/applications/kiri-mode.desktop
%{_datadir}/kwin/scripts/kiri/
%{_datadir}/kwin/shaders/kiri_corners_core.frag
%{_datadir}/kwin/shaders/kiri_ring_core.frag
%{_datadir}/kwin/shaders/kiri_ring_core.vert
%{_datadir}/kwin/shaders/kiri_shadow_core.frag
%{_mandir}/man1/kiri-mode.1*
%{_mandir}/man1/kiri-update.1*
%{_mandir}/man1/niri2kiri.1*
%{_unitdir}/kiri-update.service
%{_unitdir}/kiri-update-kwin.service
%{_unitdir}/kiri-update-login.service
%{_unitdir}/kiri-update.timer
%{_licensedir}/%{name}/LICENSE
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_decorations.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_desktop_switch.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_mirror.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_motion.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_overview.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_swipe.so

%changelog
%autochangelog
