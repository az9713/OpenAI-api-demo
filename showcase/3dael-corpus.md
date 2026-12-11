# 3DAEL gloss case preparation

The next evaluation uses the ten Three.js scenes from 3DAEL revision
51016417c4b3514d5cb84746cde0986b1fbe6f01. It preserves the upstream roughness
injector and targets its MAT-01 criterion. Each scene contributes a control
and two mutations at magnitudes 0.4 and 0.8. Mutation presence is the
reference label. It does not guarantee that a rendered defect is perceptible.
Report comparisons by scene and magnitude, with abstentions and discordant
pairs. The ten scenes are the units for any scene-level uncertainty estimate.

The capture adapter uses the original authored view as front and derives
rear, side, and top cameras. It keeps the lighting fixed and stages local HTML
and a local Three.js r170 dependency via Playwright route fulfillment. Use a
capture environment with outbound traffic blocked at the process or host
level. Playwright routes control page requests. Browser background traffic
is a separate concern.

Install the repository requirements and Playwright 1.51 or later. Use a pinned
local 3DAEL checkout and its matching local Three.js r170 module. To use an
installed Chromium-compatible browser, supply its executable with --browser.

~~~powershell
python -m unittest discover -s tests -p "test_3dael_capture.py" -v
python -m showcase.capture_3dael PATH_TO_CHECKOUT PATH_TO_THREE_MODULE lab-output/3dael-smoke --only chair
python -m showcase.capture_3dael PATH_TO_CHECKOUT PATH_TO_THREE_MODULE lab-output/3dael-gloss
~~~

Capture writes images, a manifest with expected labels, and provenance with
scene names, magnitudes and source digests. Check the smoke captures for
camera framing and mutation effects before using the manifest. Keep the
manifest local. The evaluator sends images and the common prompt while
retaining the expected label locally for scoring.

~~~powershell
python -m showcase --live vision --manifest lab-output/3dael-gloss/manifest.json --cases 30 --workers 2
~~~

The case matrix and manifest loading passed offline. Chromium captures and
paid judging remain unverified. The managed Windows session reported an
active proxy and lacked administrator rights to verify OS-level egress
isolation. No new paid calls were made in this preparation pass.

