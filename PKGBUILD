# Maintainer: dotflac <dotflac@tuta.io>
pkgname=snarf-git
pkgver=0.1.0
pkgrel=1
pkgdesc="A modern IRC bot for YouTube rehosting and currency conversion"
arch=('any')
url="https://github.com/dotflac/snarf"
license=('MIT')
depends=('python' 'uv' 'yt-dlp' 'ffmpeg' 'libnotify')
makedepends=('git')
provides=('snarf')
conflicts=('snarf')
source=("snarf::git+https://github.com/dotflac/snarf.git"
        "snarf.service")
sha256sums=('SKIP'
            'bca120f4b7e8fe03a020e7093aea3aec69d65794fa62e24e4ba6cac42404f14f')

pkgver() {
  cd "$srcdir/snarf"
  git describe --long --tags | sed 's/\([^-]*-g\)/r\1/;s/-/./g'
}

package() {
  cd "$srcdir/snarf"
  
  # Install the source code
  install -d "$pkgdir/opt/snarf"
  cp -r src/ pyproject.toml README.md GEMINI.md "$pkgdir/opt/snarf/"
  
  # Install the systemd service
  install -Dm644 "$srcdir/snarf.service" "$pkgdir/usr/lib/systemd/user/snarf.service"
  
  # Create a symlink for the executable (optional, since uv run is used)
  install -d "$pkgdir/usr/bin"
  echo -e "#!/bin/bash\ncd /opt/snarf && uv run snarf \"\$@\"" > "$pkgdir/usr/bin/snarf"
  chmod +x "$pkgdir/usr/bin/snarf"
}
