# Installing OpenBEXI IDE 1.2.2 RC 2 and SPELL 0.8.0 RC 3

These paired prereleases are for local simulation and evaluation. Keep the simulator on a trusted machine and use simulated targets only. Production qualification remains open.

## Choose an installation

| Goal | Files to download |
| --- | --- |
| Explore as a controller without installing anything | [Live demo](https://arcazj.github.io/openbexi_ide/) or [offline demo](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-SPELL-demo.zip) |
| Run native SPELL procedures against the simulator | [Portal and Compose launcher](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Portal-0.8.0-rc.3.zip) and [both Docker images](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Docker-0.8.0-rc.3-linux-amd64.tar.gz) |
| Install the desktop IDE and Python components | [Windows x64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-windows-x64.zip) or [Linux x86-64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-linux-x86_64.zip) |
| Inspect the standalone portal without a server | [Standalone web interface](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Standalone-0.8.0-rc.3.zip) |
| Install the JetBrains client | [OpenBEXI SPELL plugin](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/openbexi-spell-0.8.0.zip) |

Compare each download with the matching [IDE checksums](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/SHA256SUMS.txt) or [SPELL checksums](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/SHA256SUMS.txt). On Windows run `Get-FileHash .\filename -Algorithm SHA256`. On Linux use `sha256sum filename`. Checksums cover the uploaded release files. GitHub generates the two source archives separately.

## Local simulator on Windows or Linux

Use 64-bit CPython 3.13, Docker with Linux/amd64 containers and Docker Compose v2. On Windows enable Docker Desktop file sharing for the extracted folder. The launcher uses the Python standard library. The desktop install is optional.

1. Extract the **Portal** ZIP into a new writable directory. Keep `openbexi_ide` and `openbexi_spell_plugin` side by side. Put the Docker archive alongside them. Open a terminal in this directory.
2. Run the following commands. On Linux use `python3.13` in place of `py -3.13`.

```text
docker load --input OpenBEXI-SPELL-Docker-0.8.0-rc.3-linux-amd64.tar.gz
py -3.13 openbexi_ide/scripts/portal_compose.py up
py -3.13 openbexi_ide/scripts/portal_compose.py ps
```

3. Open the [local portal](http://127.0.0.1:19444/workspace/). Wait for **Connected** and a free worker. On a fresh local simulator use `openbexi` for both login and password. Change the password in **Admin → Users**. Never expose this loopback service or its demo credentials to a network.
4. Open **Timeline → Select procedures → Test**, select `prompt_checkout` and choose **Preview → Start now**. Select the session, choose **Control** and follow the prompts. Check command receipts on the **DSS** page.
5. After jobs finish, run `py -3.13 openbexi_ide/scripts/portal_compose.py stop`. This retains the volumes. Run `up` to start again. Keep the extracted directories in place.

The launcher generates the Compose configuration with absolute read-only mounts and starts a host observer. It loads the driver from this pair of source trees. Docker uses the image IDs directly with pulling disabled. An import that prints image IDs without repository names is expected.

| Linux/amd64 runtime | Docker image ID |
| --- | --- |
| Gateway and DSS | `sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2` |
| Native worker | `sha256:489ff81aaa52ecbf09b4281499ed00f22fdd8b19e51e133a0202f2bbb6a40413` |

If a service fails, inspect `docker compose -p spell-redesign logs --tail 80` and confirm both IDs with `docker image inspect`. See the [simulation guide](https://github.com/arcazj/openbexi_ide/blob/v1.2.2-rc.2/docs/SPELL_PORTAL_SIMULATION.md) for worker limits, state and recovery.

## Offline desktop install

Use 64-bit CPython 3.13 with `venv` and `ensurepip`. Linux requires glibc 2.34 or later, a graphical desktop and the Qt 6 system libraries including OpenGL, EGL, XKB and XCB. Install these operating system prerequisites before disconnecting. Extract one platform ZIP into an empty directory. In that directory run the commands for your platform.

**Windows PowerShell**

```powershell
py -3.13 install.py
.\.venv\Scripts\openbexi-ide.exe
```

**Linux**

```sh
python3.13 install.py
./.venv/bin/openbexi-ide
```

The installer verifies every bundled wheel and creates a private `.venv` with the IDE, Qt desktop dependencies, simulator SDK, server, host, shared plugin and DSS Python packages. It uses no package index. The native runtime is supplied in the separate Docker archive. Installing the wheels alone does not start a simulator.

**Windows users should run the server in Docker.** The desktop IDE runs natively on Windows. The server command needs Linux file locking (`fcntl`), so use the Compose launcher above for server execution.

The JetBrains ZIP targets IntelliJ platform builds 261 through 262.* with XDebugger. In a compatible host choose **Settings → Plugins → Install Plugin from Disk**, select the intact ZIP and restart. The client requires Python 3.13 and the IDE core. Its server workspace requires a separately configured authenticated gateway. This candidate was compiled with SDK build 263.8311.190. Its declared host range remains 261–262 and host acceptance remains open.

## Browser packages

Extract either browser ZIP and open `index.html` in Chrome or Edge. **Demo** starts as Flight-01 and simulates playback in your browser. **Standalone** opens the portal with offline drafts and examples. Live actions require a server connection.

## Upgrade and rollback

Finish active sessions, stop the previous deployment and back up its data volumes and project directory. Keep the original images and package files. Use a fresh directory and virtual environment, since release candidates share internal package versions. For an isolated simulator trial add `--project spell-redesign-rc3 --port 19643` before `up`, `ps` and `stop`, then browse to port 19643. For rollback stop the trial and start the previous project with its original images and data. Avoid downgrading a database in place.
