# Offline ArUco pose experiment

This module evaluates square-marker pose candidates using declared camera
calibration and marker dimensions. It is not connected to video preview,
navigation or flight control.

## Inputs

- An ArucoTarget with detector-ordered corners.
- Validated OpenCV pinhole calibration.
- Matching image dimensions.
- The outer black square's side length in metres.

Corner coordinates must be finite, inside the image and form a convex
quadrilateral. Corners must not be reordered by their screen positions.

## Output meaning

estimate_square_pose_candidates() uses SOLVEPNP_IPPE_SQUARE and retains
finite candidates whose four marker corners have positive camera depth.

Each candidate contains:
- A Rodrigues rotation vector in radians.
- Translation in metres, expressed in camera coordinates.
- Pixel reprojection RMSE.

Camera axes are x rightward, y downward and z forward. The transform maps
marker coordinates into camera coordinates; it is not a drone/world pose.
The translation z component is optical-axis depth, not Euclidean range
or vehicle altitude.

Multiple candidates remain explicit. The function does not select a
physically verified solution or convert reprojection error into confidence.

## Synthetic validation and limits

Tests recover a known synthetic pose and exercise invalid inputs.
They also demonstrate that doubling the declared marker size doubles the
estimated translation while retaining a low reprojection error.

Therefore, low pixel error does not verify marker scale, calibration
accuracy or the correct physical solution. Positive depth alone is also
insufficient to establish correctness.

No measured camera calibration or physical marker measurement is included.
Frame freshness and source association remain caller responsibilities.
No movement, navigation or landing commands are produced.

Reference:
https://docs.opencv.org/4.13.0/d5/d1f/calib3d_solvePnP.html
A rendered synthetic marker is also perspective-warped into an image,
detected with the real ArUco detector, and passed to the pose solver.
At least one candidate must recover the known synthetic transform within
test-specific tolerances. This includes pixel rasterization effects but
does not establish real-camera accuracy.

## Run the synthetic demonstration

```bash
python3 -m simulation.demo_synthetic_aruco_pose
```

The demo uses mathematically projected corners from a known synthetic
transform and prints the pose candidates. It does not read a camera,
detect a marker image or select a physically verified solution.
The rendered-image detection path is covered separately by tests.
Synthetic pose recovery is also tested with nonzero distortion vectors
of 4, 5, 8, 12 and 14 coefficients. These checks exercise parameter use
in projection and pose recovery; they do not validate a physical lens.