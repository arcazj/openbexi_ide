# Reproduce the local Linux source run. Supply a fresh output directory.
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][string]$BrowserWheels
)
$ErrorActionPreference='Stop'
$ide=(Get-Location).Path
$spell=(Resolve-Path -LiteralPath (Join-Path $ide '..\openbexi_spell_plugin')).Path
$wheels=(Resolve-Path -LiteralPath $BrowserWheels).Path
if (Test-Path -LiteralPath $OutputDirectory) {throw 'Use a new output directory to preserve past receipts.'}
$report=(New-Item -ItemType Directory -Path $OutputDirectory).FullName
$archive=Join-Path $report 'base.tar'
$runner='sha256:509e910592dedece1d466431dff3decbcca4aca3b827ca99ada8d8ffa55bc9a8'
$settings=@('--rm','--mount','type=volume,destination=/tmp','--name',"obx-portal-v08-foundation-$PID",'--network','none','-v',"${spell}:/input:ro",'-v',"${ide}:/ide:ro",'-v',"${wheels}:/wheels:ro",'-v',"${report}:/receipts",'-w','/work','-e','GIT_CONFIG_COUNT=3','-e','GIT_CONFIG_KEY_0=safe.directory','-e','GIT_CONFIG_VALUE_0=/work','-e','GIT_CONFIG_KEY_1=safe.directory','-e','GIT_CONFIG_VALUE_1=/ide','-e','GIT_CONFIG_KEY_2=safe.directory','-e','GIT_CONFIG_VALUE_2=/input','-e','PYTHONPATH=/tmp/browserdeps:/tmp/work/server/src:/tmp/work/src:/tmp/work/driver_plugin/src:/ide/src:/tmp/work/scripts','-e','QT_QPA_PLATFORM=offscreen','-e','PYTHONDONTWRITEBYTECODE=1','--entrypoint','sh',$runner,'-ec')
git -c "safe.directory=$($spell.Replace('\','/'))" -C $spell archive --format=tar "--output=$archive" HEAD
if($LASTEXITCODE){exit $LASTEXITCODE}
$script='mkdir -p /tmp/work && cd /tmp/work && tar -xf /receipts/base.tar && cp /input/.github/workflows/*.yml .github/workflows/ && cp /input/server/src/openbexi_spell_server/effects.py /input/server/src/openbexi_spell_server/mutex.py server/src/openbexi_spell_server/ && cp /input/server/tests/test_effects.py server/tests/ && cp /input/docs/v0.8/RELEASE_GATES.json /input/docs/v0.8/CURRENT_STATUS.md docs/v0.8/ && cp /input/README.md README.md && ln -s /input/.git .git && python -m pip install --disable-pip-version-check --no-index --no-deps --target /tmp/browserdeps /wheels/*.whl >/dev/null && python -m pytest -v --durations=10 -p no:cacheprovider server/tests --junitxml=/receipts/local.xml >/receipts/local.log 2>&1'
docker run @settings $script
$code=$LASTEXITCODE
Get-Content -LiteralPath (Join-Path $report 'local.log') -Tail 8
exit $code
