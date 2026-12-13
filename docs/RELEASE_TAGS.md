# OpenBEXI IDE version history

Current prerelease · [v1.2.2-rc.2](https://github.com/arcazj/openbexi_ide/releases/tag/v1.2.2-rc.2) · [Release notes](RELEASE_NOTES.md) · [Installation](INSTALL.md)

Use [main](https://github.com/arcazj/openbexi_ide/tree/main) for the current source and [GitHub Pages](https://arcazj.github.io/openbexi_ide/) for the browser demo. The demo [ZIP](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) and [checksum](https://arcazj.github.io/openbexi_ide/SHA256SUMS.txt) are published together on Pages.

The table records the GitHub tags retired on December 13, 2026. Each link opens the exact source revision. File counts refer to uploaded release assets at that time and exclude generated source archives. SPELL v0.8 production qualification remains on hold.

| Former tag | Source commit | Release files |
| --- | --- | ---: |
| `v1.2.2-rc.1` | [`86c020935`](https://github.com/arcazj/openbexi_ide/commit/86c020935b28f37afb1482d4bacf4f174d4f8976) | [4 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/480714116) |
| `v1.2.1` | [`08c314fb6`](https://github.com/arcazj/openbexi_ide/commit/08c314fb6b802b407cbabe01777072884d2b7504) | [14 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/428225663) |
| `v1.2.0` | [`7585d221a`](https://github.com/arcazj/openbexi_ide/commit/7585d221a58fcfe178b93046c691ad74a92148e9) | [13 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/419427777) |
| `v1.1.1` | [`df5cf999c`](https://github.com/arcazj/openbexi_ide/commit/df5cf999c9060bdad5ccd688bc0b4a353cf167f4) | [14 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/419257952) |
| `v1.1.0` | [`8ec46d438`](https://github.com/arcazj/openbexi_ide/commit/8ec46d438c984952d500b27d2ba63701f557e01d) | [16 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/416199223) |
| `1.0` | [`ae94be030`](https://github.com/arcazj/openbexi_ide/commit/ae94be0308ba934de5e59e093749d0966d3fc4e0) | [8 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/414398033) |
| `v1.0.0rc4` | [`cf9baca7b`](https://github.com/arcazj/openbexi_ide/commit/cf9baca7bad28cb515b7b3a987a4f9a227e19c1e) | [7 files](https://api.github.com/repos/arcazj/openbexi_ide/releases/413587398) |
| `v0.2.0` | [`54ef500f9`](https://github.com/arcazj/openbexi_ide/commit/54ef500f9fa9389f24815ac2f7c8c72f1e754760) | 0 |
| `v0.1.0` | [`0175795f7`](https://github.com/arcazj/openbexi_ide/commit/0175795f77d86f322b4b352ce391dd61d0af832a) | 0 |

## Download an archived file

GitHub no longer lists these releases after the tags were removed. The former download links return 404. The file counts above link directly to the retained GitHub release records. Each record lists the file names, asset API URLs and SHA-256 digests.

This PowerShell example downloads and verifies the archived checksum list. To retrieve another file, replace the release URL with the link from its row and set `$name` to the exact asset name. Use the `url` field for the asset. The `browser_download_url` field depends on the retired tag.

```powershell
$release = Invoke-RestMethod -Uri 'https://api.github.com/repos/arcazj/openbexi_ide/releases/480714116'
$name = 'SHA256SUMS.txt'
$asset = $release.assets | Where-Object { $_.name -ceq $name }
if (-not $asset) { throw "File absent from this release" }
if (Test-Path -LiteralPath $name) { throw "Choose a folder without this file" }
curl.exe --fail --location --silent --show-error --header "Accept: application/octet-stream" --output $name $asset.url
if ($LASTEXITCODE) { throw "GitHub download failed" }
$hash = (Get-FileHash -LiteralPath $name -Algorithm SHA256).Hash
if ("sha256:$hash" -ne $asset.digest) { throw "Checksum mismatch" }
```
