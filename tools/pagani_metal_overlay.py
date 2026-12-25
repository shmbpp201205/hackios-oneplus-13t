"""Build a read-only, RAM-only HakiOS volume for physical Adreno tests."""
import argparse
import datetime
import hashlib
import os
import plistlib
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
ios = Path("/tmp/ios27-24B119")
orig = ios/"overlay.ax2nb0rx"
graphics = ios/"graphics-k90/metal.LUY6vVQb/lib"
parser = argparse.ArgumentParser()
parser.add_argument("--system", action="store_true")
parser.add_argument("--mps", action="store_true")
parser.add_argument("--surface", action="store_true")
parser.add_argument("--render", action="store_true")
parser.add_argument("--home", action="store_true")
parser.add_argument("--fresh", action="store_true")
parser.add_argument("--texture",action="store_true")
parser.add_argument("--desktop",action="store_true")
parser.add_argument("--offline-shell",action="store_true")
parser.add_argument("--observe-input",action="store_true")
parser.add_argument("--blur",action="store_true")
parser.add_argument("--fast",action="store_true")
parser.add_argument("--wall",action="store_true")
parser.add_argument("--phase",action="store_true")
parser.add_argument("--stripe",action="store_true")
parser.add_argument("--reuse",action="store_true")
parser.add_argument("--inspect",action="store_true")
parser.add_argument("--bound",action="store_true")
parser.add_argument("--titanium",action="store_true")
parser.add_argument("--source",action="store_true")
parser.add_argument("--mirror",action="store_true")
parser.add_argument("--audit",action="store_true")
parser.add_argument("--replica",action="store_true")
parser.add_argument("--staging",action="store_true")
parser.add_argument("--still",action="store_true")
parser.add_argument("--owned",action="store_true")
parser.add_argument("--geometry",action="store_true")
parser.add_argument("--lens",action="store_true")
parser.add_argument("--stream",action="store_true")
parser.add_argument("--hints",action="store_true")
parser.add_argument("--origins",action="store_true")
parser.add_argument("--held",action="store_true")
parser.add_argument("--track",action="store_true")
parser.add_argument("--slab",action="store_true")
parser.add_argument("--pair",action="store_true")
parser.add_argument("--trio",action="store_true")
parser.add_argument("--tally",action="store_true")
parser.add_argument("--unique",action="store_true")
parser.add_argument("--scope",action="store_true")
parser.add_argument("--lean",action="store_true")
parser.add_argument("--drain",action="store_true")
parser.add_argument("--labels",action="store_true")
parser.add_argument("--constants",action="store_true")
parser.add_argument("--fifo",action="store_true")
parser.add_argument("--planes",action="store_true")
parser.add_argument("--compact",action="store_true")
parser.add_argument("--slices",action="store_true")
parser.add_argument("--turnaround",action="store_true")
parser.add_argument("--palette",action="store_true")
parser.add_argument("--studio",action="store_true")
parser.add_argument("--watch-app",action="store_true")
parser.add_argument("--controller-offline",action="store_true")
parser.add_argument("--offline-queue",action="store_true")
parser.add_argument("--first-page",action="store_true")
parser.add_argument("--resident",choices=("meter","budget"))
parser.add_argument("--adaptive",action="store_true")
parser.add_argument("--demand",action="store_true")
parser.add_argument("--prefetch",action="store_true")
parser.add_argument("--responsive-driver",type=Path,
                    help="Verified local Metal build receipt for the responsive trial")
parser.add_argument("--observe-unlock",action="store_true",
                    help="Observe only the existing first automatic unlock")
parser.add_argument("--prismatics",action="store_true")
parser.add_argument("--fresco",action="store_true")
parser.add_argument("--ochre",action="store_true")
parser.add_argument("--stock-shaders",action="store_true")
parser.add_argument("--static-icons",action="store_true")
parser.add_argument("--split-preview",action="store_true")
parser.add_argument("--nav-test",action="store_true")
parser.add_argument("--hands-on",action="store_true")
parser.add_argument("--dual128",action="store_true")
args = parser.parse_args()
if args.dual128 and not args.adaptive: parser.error("dual128 requires adaptive")
if args.mps and not args.system: parser.error("--mps requires --system")
if args.surface and not args.mps: parser.error("--surface requires --mps")
if args.render and not args.surface: parser.error("--render requires --surface")
if args.home and not args.render: parser.error("--home requires --render")
if args.fresh and not args.home: parser.error("--fresh requires --home")
if args.texture and not args.fresh: parser.error("--texture requires --fresh")
if args.desktop and not args.texture: parser.error("--desktop requires --texture")
if args.offline_shell and not args.desktop: parser.error("--offline-shell requires --desktop")
if args.observe_input and not args.render: parser.error("--observe-input requires --render")
if args.blur and not (args.observe_input and args.offline_shell): parser.error("--blur requires the observed offline guest")
if args.fast and not args.blur: parser.error("--fast requires --blur")
if args.wall and not args.fast: parser.error("--wall requires --fast")
if args.phase and not args.wall: parser.error("--phase requires --wall")
if args.stripe and not args.phase: parser.error("--stripe requires --phase")
if args.reuse and not args.phase: parser.error("--reuse requires --phase")
if args.inspect and not (args.reuse and args.stripe): parser.error("--inspect requires --reuse and --stripe")
if args.bound and (not args.reuse or args.inspect): parser.error("--bound requires regular --reuse")
if args.titanium and (not args.bound or args.stripe): parser.error("select one collection")
if args.source and not args.titanium: parser.error("--source requires --titanium")
if args.mirror and (not args.titanium or args.source): parser.error("--mirror requires stock --titanium")
if args.audit and not args.mirror: parser.error("--audit requires --mirror")
if args.replica and not args.audit: parser.error("--replica requires --audit")
if args.staging and not args.replica: parser.error("--staging requires --replica")
if args.still and not args.staging: parser.error("--still requires --staging")
if args.owned and not args.still: parser.error("--owned requires --still")
if args.geometry and not args.owned: parser.error("--geometry requires --owned")
if args.lens and not args.owned: parser.error("--lens requires --owned")
if args.stream and not args.lens: parser.error("--stream requires --lens")
if args.hints and not (args.stream and args.geometry): parser.error("--hints requires --stream and --geometry")
if args.origins and not args.hints: parser.error("--origins requires --hints")
if args.held and (not args.hints or args.origins): parser.error("--held needs --hints alone")
if args.track and (not args.hints or args.origins): parser.error("--track needs the 24B119 texture usage fix")
if args.slab and not (args.track and args.held): parser.error("--slab needs the retained and tracking build")
if args.pair and not args.slab: parser.error("--pair needs slab")
if args.trio and not args.pair: parser.error("--trio needs the batch driver")
if args.tally and not args.trio: parser.error("--tally needs the three-lane driver")
if args.unique and not args.tally: parser.error("--unique needs the timed driver")
if args.scope and (not args.unique or args.nav_test or args.hands_on):
    parser.error("--scope needs the plain timed gesture lab")
if args.lean and not args.scope: parser.error("--lean needs the scope lab")
if args.drain and not args.scope: parser.error("--drain needs the scope lab")
if args.labels and not (args.drain and args.lean): parser.error("--labels needs the compact timed driver")
if args.constants and not args.labels: parser.error("--constants needs the compact AIR driver")
if args.fifo and not args.constants: parser.error("--fifo needs the temporary constant storage fix")
if args.planes and not args.fifo: parser.error("--planes needs the FIFO completion profile")
if args.compact and not args.planes: parser.error("--compact needs the plane stage profile")
if args.slices and not args.compact: parser.error("--slices needs the compact draw profile")
if args.turnaround and not args.slices: parser.error("--turnaround needs the bounded two-card guest")
if args.palette and not args.turnaround: parser.error("--palette needs the stock icon test")
if args.studio and not args.palette: parser.error("--studio needs the layer observer")
if args.watch_app and (not args.studio or not args.stock_shaders or args.split_preview):
    parser.error("--watch-app requires the stock-shader launch lab")
if args.controller_offline and not (args.offline_shell and args.stock_shaders):
    parser.error("offline controller adapter requires the offline 24B119 graphics image")
if args.offline_queue and (args.controller_offline or not (args.offline_shell and args.stock_shaders)):
    parser.error("Preferences queue test requires the stock offline guest without controller adapter")
if args.first_page and not (args.offline_shell and args.studio and args.stock_shaders and args.turnaround):
    parser.error("First page test is limited to the offline stock graphics lab")
if args.resident and not (args.offline_queue and args.stock_shaders and
        ((args.fresco and not args.ochre) or args.split_preview)):
    parser.error("The allocation trial requires the offline stock-shader guest")
if args.adaptive and not args.demand:
    parser.error("--adaptive requires --demand")
if args.demand and args.prefetch:
    parser.error("choose one resource policy")
if (args.demand or args.prefetch) and not (args.responsive_driver and args.geometry and args.studio and args.offline_queue and args.first_page):
    parser.error("--prefetch requires the offline first-page responsive guest")
if args.responsive_driver and args.resident!="budget":
    parser.error("--responsive-driver requires the bounded image-cache profile")
if args.observe_unlock and (not args.responsive_driver or not args.studio or
                           args.hands_on or args.first_page):
    parser.error("--observe-unlock requires the automatic responsive page trial")
if args.prismatics and not args.studio: parser.error("--prismatics needs the layer observer")
if args.fresco and (not args.studio or args.prismatics): parser.error("--fresco requires the isolated stock icon test")
if args.ochre and (not args.fresco or args.static_icons): parser.error("--ochre measures unmodified artwork")
if args.stock_shaders and not (args.mps and args.geometry and (args.studio or args.split_preview)):
    parser.error("--stock-shaders requires the full desktop and MPS libraries")
if args.static_icons and not (args.studio or args.split_preview):
    parser.error("--static-icons needs the stock grid or its interactive counterpart")
if args.split_preview and not (args.hands_on and args.unique and not args.scope and not args.nav_test):
    parser.error("--split-preview needs the hands-on profile and unique bindings only")
if args.nav_test and (not args.unique or args.hands_on or not args.track):
    parser.error("navigation controls are for the two-chart lab only")
if args.hands_on and not (args.slab and args.geometry and args.track):
    parser.error("interactive preview requires the validated native poster and driver")


def check(path,digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected input: {path}")


check(orig/"root-phone.apfs","1bf0a2a0584d4b2ba7f902aeae325f10d492df1bd56b3f0a61af7f79d4e4577f")
check(ios/"pagani-image-tree/System/Library/Extensions/AppleMetalGLRenderer.bundle/default.metallib",
      "ad38ffef1caa7fdfea1f89db794659e2c91e7528c7dd2970d05406a10bd2aded")
link = ios/"pagani-image-tree/System/Library/Extensions/HakiosMetal.bundle"
if link.readlink() != Path("/hakios/lib/HakiosMetal.bundle"):
    raise ValueError("Metal path mismatch")
files = {"libannibaleair.dylib":"9e9833039363251da3fad38b57a963ad37268fe485f53694157ddcc057376967",
         "HakiosMetal.bundle/Info.plist":"48f8bc8ee2235bb9a30f108378fb81410b0b384288a90b3431984b8ab689b4eb",
         "HakiosMetal.bundle/HakiosMetal":"4a28e62c36199102ad476665664dbd2fe601ec9c1a15851549d4912031aa7a62"}
if args.render:
    graphics=ios/"graphics-k90/metal.6aGzRlmn/lib"
    files["libannibaleair.dylib"]="2eb657ecf77c5089b02b1fe386881925dad28cda0b21e4961d08ee7f853b4a92"
    files["HakiosMetal.bundle/HakiosMetal"]="5a2f5f8f84fed6c38bae0404bbde2e461376ad0f680a828f22e35c25845caab6"
if args.home:
    graphics=ios/"graphics-k90/metal.xxohlHCy/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="0675809ac474ba05b73b5fe647752d43d28f8d3bd33cd4ba3dbb6785d5851db8"
if args.texture:
    graphics=ios/"graphics-k90/metal.pQiTiwoZ/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="65ba3e40616537e2a2d682803f572c4648047435504c968b44ff4d5aef3bcf40"
if args.blur:
    graphics=ios/"graphics-k90/metal.5s7cXkUN/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="f160643cb0423d60a2b9c3f4f38b1839ff815fdf4cf5efc993e84e91d4a35135"
if args.fast:
    graphics=ios/"graphics-k90/metal.uxsDuGIk/lib"
    files["libannibaleair.dylib"]="49aea0408dc8321089e77bf909418c9468b98e2bc9e515b4f1e95496ce65697a"
if args.wall:
    graphics=ios/"graphics-k90/metal.AYREpcAm/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="898b8984a8632a503d5102b48796d287fd7f5741f2885e662baa0fa43f3eb80d"
if args.phase:
    graphics=ios/"graphics-k90/metal.aFZnbEso/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="7fa81728d24b3aaf59ca078f38f1a1a33983dd9f13a9b0c724216df4cd3158f5"
if args.reuse:
    graphics=ios/"graphics-k90/metal.aynjwzX5/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="28b8f6ed63b228c8b5932ff5c80df0ada082168b219286b46eaf99ebf8512ecf"
    files["libannibaleair.dylib"]="05cd4c95ec474aa2b627a3da9c6be7c16061fdc458fa774bc95a81b0447f072d"
if args.inspect:
    graphics=ios/"graphics-k90/metal.3TxdsEJB/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="cb2226872027a300e20c2348bcbc28eb5c8912cd0e1a2676f514fbf38de2a1c8"
if args.bound:
    graphics=ios/"graphics-k90/metal.bPP0sC14/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="c8a7ce9fb00a8f75f412c70afaa10725c1b3dc41b627e1e6e5d813b816ee9f8e"
    files["libannibaleair.dylib"]="d9e010950c798fbe0b6454c8f3f2618f1b2bbdafba670fbc5d4e4bb69732b876"
if args.source:
    graphics=ios/"graphics-k90/metal.PFsHCtmR/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="a058972820b0801fe9bef626e0d856a62152a2d139c4a42b362b8be701dc8976"
if args.mirror:
    graphics=ios/"graphics-k90/metal.MXR9osNk/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="19b06031050f65a81ce695db6cf137e9476e627c0ea3c6ad81afbf1761750ecf"
    files["libannibaleair.dylib"]="542837f08c0a880d2d05882436e9b0d6ebe4c348c4896e6ba1ae26be799a4e0f"
if args.audit:
    graphics=ios/"graphics-k90/metal.iEPRGgJc/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="f13c59b5198425480562e1d545f9c4578d8c911859f1fd4236932238b47220f7"
if args.staging:
    graphics=ios/"graphics-k90/metal.ZwpAXXV1/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="afd213345a37ebaa0452cd058bddd02c6c0c7a2af7fcf81309860743fd153885"
    files["libannibaleair.dylib"]="1f1fbf38cbc1b99c6bd2cc62c08126aeb447cfa0c9e8b85e4575d406dbfccdca"
if args.owned:
    graphics=ios/"graphics-k90/metal.FSQvJhcm/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="caeae63f8e5467642e6f3b31feab6a469614804cc8289a6a5957e94e4e1780a4"
    files["libannibaleair.dylib"]="4f6fc048b99fa4ac8c498fb2ecf01b9d0833924775eeddca25b3cfe639c275bb"
if args.lens:
    graphics=ios/"graphics-k90/metal.OwLntSFs/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="0574db926891d75b9222cf774ee7f05b99a9c01a4c8fc6471ad24029940f88c3"
if args.stream:
    graphics=ios/"graphics-k90/metal.tXNSKY8s/lib"
    files["libannibaleair.dylib"]="0daf5dd56e8ff9b1f76fd75c55ba1252e270c4f0e346215e74e43b68c9b65618"
if args.hints:
    graphics=ios/"graphics-k90/metal.HZuzIZg4/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="b97b261b8c48c110c979f3ff068f4ae57f8b1d8e93675ee3882c9817a30e88f0"
if args.origins:
    graphics=ios/"graphics-k90/metal.Qmv1WfUp/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="aeb77bcc33270d9e8ef34375364ea303ed6aaffc487bf796cca7c1189bd64fde"
if args.held:
    graphics=ios/"graphics-k90/metal.gSxZp4ox/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="792bd5230108f1fe0e5033edf07412567b99fecbb7282db19a6c362cd56568d5"
    files["libannibaleair.dylib"]="8556daacc7705b0638208702b537aaf33aeb7a45c8390c938cc74b315f4a78d7"
if args.slab:
    graphics=ios/"graphics-k90/metal.z91tnwAv/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="0820259f915f588280a8879bb6d2170cd187cb5fd7f56e5f1f941bbcf34f8f61"
    files["libannibaleair.dylib"]="03ee07512035cdc6dedcf0086fd5369242182333a906cef623a1be517b2d0acf"
if args.pair:
    graphics=ios/"graphics-k90/metal.etneL02m/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="cf998b14477e34bac2a74ea1b7d7de121c51a2497b265a0119cbe610971ca3fb"
    files["libannibaleair.dylib"]="60407a1a754133035ffcf3d0164dd25f649fccd65b9d948873694d04111fcdec"
if args.trio:
    graphics=ios/"graphics-k90/metal.Hs9KGrNj/lib"
    files["libannibaleair.dylib"]="c402d45b3240c31b0ae9a1f6c4d4dad0a2ef1e6e35e372a03c4e62d9445a00d2"
if args.tally:
    graphics=ios/"graphics-k90/metal.f8Vm5Qgr/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="5f05b19f43b6308c597652e2f39b569ed83d3d9b9ca48e9e42a5ce7fe9f7d176"
if args.unique:
    graphics=ios/"graphics-k90/metal.X9Dm6Zky/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="eb81488848602687e198d840f6532ae74a0a3300389bdd8487e2e19f69fd35f8"
if args.scope:
    graphics=ios/"graphics-k90/metal.1IoZA5L2/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="ae7739eb468daa6da4cf64354c88f1502735238b52f819e9d46fcbd5934d9f02"
if args.lean:
    graphics=ios/"graphics-k90/metal.REvbPe2R/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="c1d4d49af2cec5068ff0e0af9d970f4a03911b87b8c9dad16d1ddc4426a0bb0b"
if args.drain:
    graphics=ios/"graphics-k90/metal.PnqpTpw3/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="616bc8e7ae092babeb29d3d4b3119cc30357913e93ef0831fbb4b7a6b38646b3"
    if args.lean:
        graphics=ios/"graphics-k90/metal.ciGND18Q/lib"
        files["HakiosMetal.bundle/HakiosMetal"]="0553d09168351e4d0d89f2f65c85a56337efb5bd727761d0494293a45de7030f"
if args.labels:
    graphics=ios/"graphics-k90/metal.3rpCAhec/lib"
    files["libannibaleair.dylib"]="a8c2647177b7adc709fb325b572403302ff7a43edc3ce76117c7f1fa4b858bb7"
if args.constants:
    graphics=ios/"graphics-k90/metal.Sgxvh9Mb/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="acff1fcace713d58b67b7f517138623dfc279f19b51f75053037c9485cec9495"
    files["libannibaleair.dylib"]="0093523e5942669474b54740049e0a2aefa932a64d45b9ef3ae555bd1fb9a672"
if args.fifo:
    graphics=ios/"graphics-k90/metal.VaD3sCnU/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="7462355a04d13e2878f6318453c71859b5804b7f38da537e5b74b10982f440d8"
if args.planes:
    graphics=ios/"graphics-k90/metal.3AVxI91o/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="5d246196df6a33c8b07459066c97227d60cfe87d7f2ee1b48ff198430f9ce03d"
    files["libannibaleair.dylib"]="0588e1ca4ebe1996187ede6f91cc659b1a70779ebc8c03a31e2c7f32a1e84cff"
if args.compact:
    graphics=ios/"graphics-k90/metal.rvxkoU1T/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="b93720377d7c1e5909257b9fdf1c4b1222dd409d2a5cc212fa20b7eac430e423"
    files["libannibaleair.dylib"]="e4418a9eab757ba59428fc9c670480c17ff2cd1972e02dd731ac45f6f3e0457f"
if args.slices or args.split_preview:
    graphics=ios/"graphics-k90/metal.2WAQCVz9/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="a70354407ed8c0b7274ed10050fd1a0f9ff762bb8211dd45c5f1ee617f853b71"
    files["libannibaleair.dylib"]="57096ffea5b6014ca62df890e4507e587e1d2aef14bb04170cbc7464276716c1"
if args.palette:
    graphics=ios/"graphics-k90/metal.W4YRsTLz/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="22385d0f8207b1c26fed96c717892a6e00e4c920c39a145ddd3c8fc951658f69"
if args.studio:
    graphics=ios/"graphics-k90/metal.XNVWx34U/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="b400e8fbdada33c27b2d13786e01f7bea925c8818c430123646e7c3a7fe61f77"
if args.prismatics:
    graphics=ios/"graphics-k90/metal.htHzEuRX/lib"
    files["libannibaleair.dylib"]="f3e5d734dcfc83820b9b619518c3a5ea90bef47cb540b72e6ae12788e74dc0eb"
if args.fresco:
    graphics=ios/"graphics-k90/metal.JPsggLvt/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="b3668d7ec9899f97238b8844ce2ba67c52acbe9245c5267e8a2d3827b27ea45b"
    files["libannibaleair.dylib"]="014f952d597a9890dbdfe3ef5e29a407b2d266452bfab8d5f5a47fc70583f224"
if args.ochre:
    graphics=ios/"graphics-k90/metal.VDoUlUdF/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="b1bf6d765bc2838320d88334a9864b2b13daa1df06adfe63520597c521ef7705"
if args.stock_shaders and args.split_preview:
    graphics=ios/"graphics-k90/metal.kr7hhJJg/lib"
    files["HakiosMetal.bundle/HakiosMetal"]="8713519dff7f9d7c2a9ac6238adab37713cabe9037732c4acecf515a5cc9d858"
    files["libannibaleair.dylib"]="014f952d597a9890dbdfe3ef5e29a407b2d266452bfab8d5f5a47fc70583f224"
if args.resident:
    build,library={
        "meter":(("abY2j45Z","gFPMjMGO"),"c931bbd5083b3dc3ef0867aba6415757d76126bda77937514b9616343350620f"),
        "budget":(("OMouyHT7","kOP6Xd1L"),"4c80d360f5cb4e5580cbadf5dccabbf40a20cebeec2222a1e2de7fab0bd1fa1a")
    }[args.resident]
    graphics=ios/("graphics-k90/metal."+build[int(args.split_preview)])/ "lib"
    files["HakiosMetal.bundle/HakiosMetal"]=(
        "0c1200c80972064c08fd99e74c62e3cc85fc6e077d11a2ecc35609f85bfbf74e" if args.split_preview else
        "a9bb45579059b03999671b3bf4bbd7d5e0076856c58cc0a58300fead90192776")
    files["libannibaleair.dylib"]=library
if args.responsive_driver:
    from pagani_driver_manifest import load
    graphics,files=load(args.responsive_driver,ios/"graphics-k90")
# The packer accepts GNU mktemp's eight alphanumeric characters. Python's
# tempfile suffix can also contain underscores and intermittently failed it.
scratch=ios
if os.environ.get("PKX_RAM_BUILD")=="1":
    scratch=Path("/dev/shm")/("pagani-24B119-"+str(os.getuid()))
    scratch.mkdir(mode=0o700,exist_ok=True)
    if scratch.resolve()!=scratch or scratch.stat().st_uid!=os.getuid() or scratch.stat().st_mode&0o077:
        raise ValueError("Unsafe RAM output directory")
    if shutil.disk_usage(scratch).free<650*1024*1024:
        raise ValueError("Not enough RAM scratch space")
dest=Path(subprocess.check_output(["mktemp","-d",str(scratch/"overlay.XXXXXXXX")],text=True).strip())
print(dest,flush=True)
if args.adaptive:
    (dest/"adaptive-test").touch()
if args.demand:
    (dest/"demand-test").write_text("Manual guest, no speculative file scans\n")
if args.prefetch:
    from pagani_prefetch import emit
    emit(ios/"pagani-image-tree",dest/"pagani_prefetch_files.inc")
tree = dest/"root"
shutil.copytree(orig/"root",tree,symlinks=True)
stage = (orig/"phone.c").read_text()
anchor = "\t\texecve(init_argv[0], init_argv, envp);"
if stage.count(anchor)!=1:
    raise ValueError("Stage0 entry missing")
extra = []
if args.stripe or args.titanium:
    # Preserve access to every installed collection without copying all of
    # the system assets into the RAM volume. The two bind mounts are read-only.
    stock=ios/"pagani-image-tree/Library/Wallpaper"
    filename="DefaultWallpapers~iphone.plist"
    collection="Collections/Stripe.wallpaperCollection"
    asset=collection+"/Wallpapers/7370.Stripe_Yellow.wallpaper/Wallpaper.plist"
    check(stock/filename,"bdf87de7e7d1cbf0e6fecc07d6ab76395bacf60640f202af81d2d3489ba0a6e3")
    check(stock/collection/"WallpaperCollection.plist","2a4862d3a6d8101b0540ef5ed9dbc9af5251d94f1eff95c270b87cc9aa2016df")
    wid=7370
    label="Stripe 7370"
    if args.titanium:
        collection="Collections/Titanium-D83-D84.wallpaperCollection"
        asset=collection+"/Wallpapers/7580.Titanium_Blue-D83.wallpaper/Wallpaper.plist"
        check(stock/asset,"a2a752746d8d076ee1af52f85790f2a0a6a8608127debbcc03e1b39d64ddb283")
        model=plistlib.loads((stock/asset).read_bytes())
        assert model["productTypes"]==["iPhone16,1"] and model["identifier"]==7580
        caml=model["assets"]["lockAndHome"]["default"]["backgroundAnimationFileName"]
        homefile=(stock/asset).parent/caml/"assets/HOME.HEIC"
        check(homefile,"449b2875a23288511e6b016b6daf17505c98a2411c56594445517e4179eb275e")
        wid=7580
        label="Titanium 7580"
    else:
        check(stock/asset,"9eeec71b51c37f1e0936f87c4fd16a2841eeb8a28427163027e560c9942d830b")
    defaults=plistlib.loads((stock/filename).read_bytes())
    cid=plistlib.loads((stock/collection/"WallpaperCollection.plist").read_bytes())["identifier"]
    defaults["default"]={"wallpaperIdentifier":wid,"collectionIdentifier":cid}
    defaults["iPhone16,1"]={"default":defaults["default"]}
    (tree/"wall").mkdir()
    (tree/"wall-stock").mkdir()
    asset_bytes=(stock/asset).stat().st_size
    if args.geometry:
        from pagani_wallpaper import make_collection, SOURCE_CLASS, PANEL_CLASS
        check(stock/"Collections/Collections~iphone.plist","d546a9acbe32a0d6385d1eb3ba4aabc9ce2cf6c4bf9177fba47ccca581f25647")
        check(stock/collection/"WallpaperCollection.plist","b48d235161c47dbca702640c6742bfb1de693552d481b15dfc4cd98a8e97444c")
        make_collection(stock/"Collections",tree/"wall/Collections")
        asset_bytes=(tree/"wall"/asset).stat().st_size
        (dest/"geometry-test").write_text(PANEL_CLASS+"\n")
        if args.track: (dest/"track-edge").write_text("Home moving edge 84px\n")
        if args.turnaround: (dest/"turnaround-test").write_text("Stock Settings icon guest lab\n")
        if args.palette: (dest/"palette-test").write_text("Stock icon source statistics\n")
        if args.studio: (dest/"studio-test").write_text("Icon provider and Settings lifecycle\n")
        if args.watch_app: (dest/"watch-test").write_text("In-process UI latency sample\n")
        if args.first_page: (dest/"first-page-test").write_text("Verified 24B119 stock grid\n")
        if args.static_icons: (dest/"icon-test").write_text("Default stock icon color recovery\n")
        if args.nav_test: (dest/"nav-test").write_text("Native UIKit automatic back button\n")
        label="Titanium 7580 405w"
    else:
        (tree/"wall/Collections").symlink_to("/hakios/wall-stock")
    f=tree/"wall"/filename
    f.write_bytes(plistlib.dumps(defaults,fmt=plistlib.FMT_BINARY))
    extra.extend([
        '\t\tif (mount("bindfs","/hakios/wall-stock",MNT_RDONLY,(void *)"/Library/Wallpaper/Collections")) goto out;',
        '\t\tif (mount("bindfs","/Library/Wallpaper",MNT_RDONLY,(void *)"/hakios/wall")) goto out;',
        f'\t\tif (stat("/Library/Wallpaper/{filename}",&st) || st.st_size!={f.stat().st_size}) goto out;',
        f'\t\tif (stat("/Library/Wallpaper/{asset}",&st) || st.st_size!={asset_bytes}) goto out;',
        f'\t\tprintf("stage0dsu: PKX110 native {label} collection available\\n");'])
    if args.geometry:
        path=homefile.relative_to(stock).as_posix().replace(SOURCE_CLASS,PANEL_CLASS)
        extra.append(f'\t\tif (stat("/Library/Wallpaper/{path}",&st) || st.st_size!={homefile.stat().st_size}) goto out;')
if args.wall:
    (dest/"poster-test").write_text("Native poster, PNG snapshots and display diagnostics\n")
    if args.inspect or args.bound: (dest/"scene-test").write_text("Wallpaper view structure and filter contrast\n")
    if args.mirror: (dest/"replica-test").write_text("Static poster source contrast only\n")
    if args.audit and not args.hands_on: (dest/"stock-read").write_text("Built-in D83 image decoder check\n")
    if args.geometry:
        pass  # No SpringBoard wallpaper replacement during collection tests.
    elif args.staging:
        (dest/"heic-test").write_text("Native D83 HEIC only\n")
        if args.still: (dest/"still-test").write_text("System static wallpaper on opaque black replicas\n")
    elif args.replica:
        jpg=root/"private/graphics-1221/D83-HOME.jpg"
        check(jpg,"c10d913c63ec6f510110d73ff1a09c2f5e52278d8c56aa1648064e690dbd9c41")
        shutil.copy2(jpg,tree/"wall/D83-HOME.jpg")
        (dest/"restore-test").write_text("Home blank D83 snapshot only\n")
    if args.phase: (dest/"phase-test").write_text("Render phases\n")
    with (tree/"etc/inject.conf").open("a") as f:
        f.write("/hakios/lib/libpagani-poster.dylib PosterBoard SpringBoard MercuryPosterExtension CollectionsPoster\n")
    extra.extend(['\t\tif (stat("/hakios/lib/libpagani-poster.dylib",&st) || st.st_size<4096) goto out;',
                  '\t\tprintf("stage0dsu: PKX110 native poster trial\\n");'])
if args.observe_input:
    (dest/"input-test").write_text("PKX110 four physical HID consumer usages\n")
    extra.append('\t\tprintf("stage0dsu: PKX110 frame timing and color probes\\n");')
if args.blur:
    (dest/"blur-test").write_text("UIKit material and Core Animation pass counters\n")
    if args.hands_on:
        (dest/"hands-on").write_text("No calibration views or automatic page turns\n")
        extra.append('\t\tprintf("stage0dsu: PKX110 interactive Home without charts\\n");')
    else:
        extra.append('\t\tprintf("stage0dsu: PKX110 UIKit blur probe\\n");')
if args.texture:
    (dest/"texture-test").write_text("24B119 texturedVertex2D texturedFragment2DFloat\n")
if args.desktop:
    mode=tree/"etc/pkx-desktop-24B119"
    if mode.exists(): raise ValueError("Unexpected desktop mode")
    mode.write_text("PKX110 24B119 disposable desktop\n")
    extra.extend([f'\t\tif (stat("/hakios/etc/pkx-desktop-24B119",&st) || st.st_size!={mode.stat().st_size}) goto out;',
                  '\t\tprintf("stage0dsu: PKX110 24B119 disposable desktop\\n");'])
if args.offline_shell:
    mode=tree/"etc/pkx-offline-24B119"
    if mode.exists(): raise ValueError("Unexpected guest mode")
    mode.write_text("PKX110 offline UI test 24B119\n")
    extra.extend([f'\t\tif (stat("/hakios/etc/pkx-offline-24B119",&st) || st.st_size!={mode.stat().st_size}) goto out;',
                  '\t\tprintf("stage0dsu: PKX110 offline UI test 24B119\\n");'])
if args.home:
    # HakiOS root26-darwin.sh SETUP=0, only on the disposable RAM /var.
    name="var/mobile/Library/Preferences/com.apple.purplebuddy.plist"
    default=root/"upstream/hakios-xnu-kernel/userland/userland"/name
    state=plistlib.loads(default.read_bytes())
    if set(state)!={"SetupDone","SetupState","SetupVersion","ForceNoBuddy"}:
        raise ValueError("Unexpected setup preferences")
    state.update(SetupDone=True,SetupFinishedAllSteps=True,SetupVersion=99,ForceNoBuddy=True,
                 SetupState="SetupUsingAssistant",SetupLastExit=datetime.datetime(2026,10,1))
    seed=tree/name
    skel=tree/"etc/var.skel"
    conf=tree/"etc/inject.conf"
    setup="/hakios/lib/libpagani-setup.dylib Setup\n"
    if seed.exists() or name in skel.read_text() or conf.read_text().count(setup)!=1:
        raise ValueError("Unexpected initial RAM data")
    if args.fresh:
        # First install from 24B119, with no earlier build to migrate from.
        # Keep the port's ordinary introduction and migration preferences
        # separate from accounts, activation and device management.
        sv=plistlib.loads((ios/"pagani-image-tree/System/Library/CoreServices/SystemVersion.plist").read_bytes())
        if (sv["ProductBuildVersion"],sv["ProductVersion"])!=("24B119","27.2"):
            raise ValueError("Unexpected product version")
        state.update(SetupVersion=11,daemonizeNeedsToRun=False)
        migration=seed.with_name("com.apple.migration.plist")
        data=plistlib.loads(migration.read_bytes())
        if data.get("LastSystemVersion")!=sv["ProductBuildVersion"]:
            raise ValueError("Unexpected migration data")
        data["DMUserDataDisposition"]={"SyntheticDidUpgrade":False,"buildVersion":sv["ProductBuildVersion"]}
        migration.write_bytes(plistlib.dumps(data,fmt=plistlib.FMT_BINARY))
        mini=seed.with_name("com.apple.purplebuddy.notbackedup.plist")
        if mini.exists() or mini.name in skel.read_text(): raise ValueError("Unexpected Mini Buddy defaults")
        mini.write_bytes(plistlib.dumps({"ShouldRunStandardMiniBuddy":False},fmt=plistlib.FMT_BINARY))
        rel=mini.relative_to(tree)
        with skel.open("a") as f:
            f.write(f"f\t600\t501\t501\t/private/{rel}\t/{rel}\n")
        extra.extend([f'\t\tif (stat("/hakios/{rel}",&st) || st.st_size!={mini.stat().st_size}) goto out;',
                      '\t\tprintf("stage0dsu: PKX110 24B119 initial RAM install\\n");'])
    seed.write_bytes(plistlib.dumps(state,fmt=plistlib.FMT_BINARY))
    with skel.open("a") as f:
        f.write(f"f\t600\t501\t501\t/private/{name}\t/{name}\n")
    conf.write_text(conf.read_text().replace(setup,"/hakios/lib/libpagani-home.dylib SpringBoard\n"))
    if args.offline_queue:
        (dest/"offline-queue").write_text("24B119 offline Preferences background observer\n")
    if args.observe_unlock:
        (dest/"unlock-observe").write_text("First existing automatic unlock only\n")
    if args.studio or args.offline_queue:
        with conf.open("a") as stream:
            stream.write("/hakios/lib/libpagani-home.dylib Preferences\n")
    if args.controller_offline:
        if "BlueTool" in conf.read_text(): raise ValueError("existing BlueTool adapter")
        with conf.open("a") as stream:
            stream.write("/hakios/lib/libpagani-controller.dylib BlueTool\n")
        (dest/"controller-offline").write_text("lab" if args.studio else "live")
        extra.append('\t\tif (stat("/hakios/lib/libpagani-controller.dylib",&st) || st.st_size<4096) goto out;')
    (tree/"lib/libpagani-setup.dylib").unlink()
    extra += [f'\t\tif (stat("/hakios/{name}",&st) || st.st_size!={seed.stat().st_size}) goto out;',
              '\t\tif (stat("/hakios/lib/libpagani-home.dylib",&st) || st.st_size<4096) goto out;',
              '\t\tprintf("stage0dsu: HakiOS SETUP=0 disposable RAM seed present\\n");']
for name, sha in files.items():
    check(graphics/name,sha)
    out = tree/"lib"/name
    out.parent.mkdir(exist_ok=True)
    shutil.copy2(graphics/name,out)
    extra.append(f'\t\tif (stat("/hakios/lib/{name}",&st) || st.st_size!={out.stat().st_size}) goto out;')
extra += ['\t\tif (stat("/hakios/bin/pkx_draw",&st) || st.st_size<4096) goto out;',
          '\t\tprintf("stage0dsu: PKX110 Metal bundle, AIR and draw test present\\n");']
if args.mps:
    mps=Path("System/Library/Frameworks/MetalPerformanceShaders.framework/Frameworks")
    rb=Path("System/Library/PrivateFrameworks/RenderBox.framework")
    supplements={
        mps/"MPSCore.framework/default.metallib":"5d0426076862cbd44004bae419bd779c8a5a6c433b95639495b891bd12589e67",
        mps/"MPSImage.framework/default.metallib":"8ba311ff376419100c30e2ceefd3641c3574eeafc3820b005c2df35b7c659b2f",
        mps/"MPSFunctions.framework/default.metallib":"aed65e48149687f43613b1707196a16c51ec8c2d04c35c14b69d8c4acc5d585c",
        rb/"archive.metallib":"ca9bcf7c56ae42e3c3e2498367a76d8fc4854046a593edbbf9b243f1997b6f79",
        rb/"default.metallib":"88b0364afbfa19ed4fd0abf59b4b489448a1ff698b93001b45b2c57b74aece84",
    }
    check(ios/"pagani-image-tree/System/Library/Frameworks/QuartzCore.framework/default.metallib",
          "c10ffd615caa05a467015b61c677c5804d6b0ff1c56f302c33761e81e4ba4dc7")
    directories=[mps,rb]
    if args.stock_shaders:
        # The K90 bridge compiles AIR. It returns MTLBinaryArchiveError for
        # native Apple GPU archives, which cannot execute on Adreno.
        check(graphics.parent/"src/annibalemetal_archive.inc",
              "5ba412434d4727f7990a4e58f90d432b7dbfefe14b3744c1cf8020590e3ad272")
        del supplements[rb/"archive.metallib"]
        ci=Path("System/Library/Frameworks/CoreImage.framework")
        icons=Path("System/Library/PrivateFrameworks/IconRendering.framework")
        directories.extend((ci,icons))
        supplements.update({
            ci/"CoreImage.metallib":"0dc32fd577ecd36a53fc716cc59383b9e226c3ae1d4f1a5937361d94a15eb075",
            ci/"default.metallib":"a2650ea71daec77e9e3ac40b5123985ed9fe172d5b9c5d688478142b8067f36b",
            ci/"ci_filters.metallib":"edcc81198e81ad244b93f33ab1b406cfc15fa8228750fe8aeeedd604bdfa89f2",
            ci/"ci_filters_stitchable.metallib":"ac51c40ec00baa7860622013fba2416017b3bc7f0ec258b75fb8e0beffda0728",
            ci/"ci_stdlib.metallib":"51d81a88a633107215c2b3ea362d57ef7eaccaa20be418524947fa475bcf8ce6",
            ci/"ci_stdlib_h.metallib":"52198b2053426e0445cda969878d4459a37baeb6d3f067c63b52253c732a2da9",
            ci/"ci_stdlib_stitchable.metallib":"eba6130d7455f9e497192af06503803f6e6e47e155e13aa0968c363d3980df2c",
            ci/"ci_stdlib_stitchable_h.metallib":"f3fdc2c0491d044c6fdb26e4b761ecee0b233f1db98e98af51f48df823434aff",
            ci/"ci_ubershader.metallib":"405276fe2e01d0487d3584c796a0f670fb57662f98d5290d1e3a1e44ad7f3407",
            icons/"binary.metallib":"5118d3929605087bad8c88956e8169be354768d5fcd3040d9b02acac175131b2",
            icons/"default.metallib":"f54fbe73ecc8c42bc53f6c80fcd4e524b0206e5791655b76491a160a4e6e1349",
        })
        (dest/"core-image").write_text("24B119 native Core Image and IconRendering GPU libraries\n")
    # Keep the original Info.plist and resources. The DSU stays mounted read-only.
    for directory in directories:
        shutil.copytree(ios/"pagani-image-tree"/directory,tree/"shaders"/directory,symlinks=True)
        extra.append(f'\t\tif (mount("bindfs","/{directory}",MNT_RDONLY,(void *)"/hakios/shaders/{directory}")) '
                     f'{{ printf("stage0dsu: bind {directory.name} failed %d\\n",errno); goto out; }}')
    for rel,digest in supplements.items():
        path=ios/"rootfs"/rel
        check(path,digest)
        target=tree/"shaders"/rel
        if target.exists() or not (target.parent/"Info.plist").is_file(): raise ValueError(rel)
        shutil.copy2(path,target)
        extra.append(f'\t\tif (stat("/{rel}",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!={path.stat().st_size}) goto out;')
    groups="MPSCore MPSImage MPSFunctions RenderBox"
    if args.stock_shaders: groups+=" CoreImage IconRendering"
    extra.append(f'\t\tprintf("stage0dsu: 24B119 {groups} {len(supplements)} shader files mounted ro\\n");')
stage = stage.replace(anchor,"\n".join(extra)+"\n"+anchor)
if args.dual128:
    import pagani_dual_init
    stage=pagani_dual_init.prepare(root,dest,stage)
(dest/"phone.c").write_text(stage)
(dest/"virt.c").write_text(stage.replace("/dev/ufs_dsu","/dev/rvblk0"))
jobs=tree/"etc/rc.jobs"
mode = "system" if args.system else "plugin"
if args.surface: mode+=" surface"
delay=15 if args.observe_input else 22
jobs.write_text(f"sleep {delay}\n/hakios/bin/pkx_draw {mode}\n"+jobs.read_text())
with (dest/"build.log").open("w") as log:
    subprocess.run(["bash",root/"tools/pagani_build.sh","overlay",dest],check=True,
                   stdout=log,stderr=subprocess.STDOUT)
print((dest/"build.log").read_text()[-740:])
