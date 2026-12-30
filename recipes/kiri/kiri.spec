Name:           kiri
Version:        1.7.1
Release:        %autorelease
Summary:        Scrollable tiling window management for KDE Plasma

License:        GPL-3.0-or-later
URL:            https://gitlab.com/SeniorMatthew/kiri
Source0:        https://gitlab.com/SeniorMatthew/kiri/-/releases/v1.7.1/downloads/kiri_1_7_1.tar.gz
# Full upstream source tree at the same tag (every file except .git),
# carried in the SRPM for archival/recovery only. The build uses
# Source0 exclusively; Source1 is never unpacked or referenced.
Source1:        https://gitlab.com/SeniorMatthew/kiri/-/archive/v1.7.1/kiri-v1.7.1.tar.gz
# SHA-256 published with the GitLab release (kiri_1_7_1.tar.gz.sha256).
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
BuildRequires:  kf6-ki18n-devel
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
echo '011797a209123721cf77a7322b8f8969159a9ca97d0c55301720b422da09f22d  %{SOURCE0}' | sha256sum --check --status
%autosetup -n kiri_1_7_1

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
install -Dpm0755 niri2kiri.py %{buildroot}%{_bindir}/niri2kiri
install -Dpm0644 LICENSE %{buildroot}%{_licensedir}/%{name}/LICENSE

# Man pages.
install -d %{buildroot}%{_mandir}/man1
install -Dpm0644 man/kiri-mode.1 %{buildroot}%{_mandir}/man1/kiri-mode.1
install -Dpm0644 man/niri2kiri.1 %{buildroot}%{_mandir}/man1/niri2kiri.1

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
test -x %{buildroot}%{_bindir}/niri2kiri
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/configs/kcm_kiri.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_decorations.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_desktop_switch.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_mirror.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_motion.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_overview.so
test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_swipe.so

%files
%{_bindir}/kiri-mode
%{_bindir}/niri2kiri
%{_datadir}/applications/kiri-mode.desktop
%{_datadir}/kwin/scripts/kiri/
%{_datadir}/kwin/shaders/kiri_corners_core.frag
%{_datadir}/kwin/shaders/kiri_ring_core.frag
%{_datadir}/kwin/shaders/kiri_ring_core.vert
%{_datadir}/kwin/shaders/kiri_shadow_core.frag
%{_mandir}/man1/kiri-mode.1*
%{_mandir}/man1/niri2kiri.1*
%{_licensedir}/%{name}/LICENSE
%{_libdir}/qt6/plugins/kwin/effects/configs/kcm_kiri.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_decorations.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_desktop_switch.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_mirror.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_motion.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_overview.so
%{_libdir}/qt6/plugins/kwin/effects/plugins/kiri_swipe.so

%changelog
%autochangelog
