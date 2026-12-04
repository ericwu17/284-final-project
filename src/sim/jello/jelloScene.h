#ifndef JELLO_SCENE_H
#define JELLO_SCENE_H

#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "colliders.h"
#include "massSpringBody.h"
#include "xpbdBody.h"
#include "softBody.h"
#include "tetMesh.h"

namespace Jello {

// A jello scene file (scene/jello/*.json). Example:
//   {
//     "description": "free text, ignored",
//     "jello":  { "size": [0.1, 0.1, 0.1], "cells": [8, 8, 8],
//                 "origin": [-0.05, 0.1, -0.05], "density": 1050,
//                 "velocity": [0, 0, 0], "initial_scale": [1, 1, 1] },
//     "solver": "mass_spring",
//     "mass_spring": { "ks": 300, "kd": 0.02, "substeps": 100, "kv": 1e5, "volume": true },
//     "xpbd":   { "edge_compliance": 0.00333, "edge_damping": 0.02, "substeps": 100,
//                 "volume_compliance": 1e-5, "volume": true },
//     "gravity": [0, -9.8, 0],
//     "ground": { "y": 0.0, "friction": 0.5 },
//     "plate":  { "size": [0.25, 0.01, 0.25], "center": [0, 0.005, 0], "friction": 0.6,
//                 "shake": { "axis": [1, 0, 0], "amplitude": 0.015, "frequency": 3.0,
//                            "start": 1.0, "ramp": 0.5 } },
//     "camera": { "target": [0.1, 0.05, 0], "distance": 0.6 }
//   }
// Cylinder / frustum instead of a box (calibration against the real jello):
//   "jello": { "shape": "cylinder", "radius": [0.0275, 0.023], "height": 0.04,
//              "rings": 5, "layers": 8, "base_center": [0, 0.01, 0],
//              "attach_bottom": true, ... }
// "attach_bottom" glues the bottom face to the plate (or holds it still).
// "edge_modulus" / "edge_viscosity" (Pa, Pa s) in "mass_spring" or "xpbd"
// replace ks, kd / edge_compliance, edge_damping with per-edge values scaled
// by each edge's volume share, so the material does not depend on the mesh.
// "shake": { "type": "step", "amplitude": A, "start": t0, "duration": T }
// moves the plate once by A along axis (minimum-jerk) instead of shaking it.
// "initial_scale" starts the block deformed: the rest pose scaled per axis
// about its center (energy tests release a squashed block in zero gravity).
// "ground": null removes the ground.
// "plate" adds a kinematic box (see KinematicPlate) on top of the ground;
// without "shake" (or with amplitude 0) it stays still.
// "camera" only affects the viewer: what the presets look at, and from how
// far (default: the block and the ground below it).
// Units are SI (meters, kg/m^3), Y is up. Every field is optional and
// defaults to the values below; unknown keys are an error, to catch typos.
struct JelloScene {
  Vector3D size = Vector3D(0.1, 0.1, 0.1);
  int cells[3] = {8, 8, 8};
  Vector3D origin = Vector3D(-0.05, 0.0, -0.05);  // minimum corner of the block
  double density = 1050;                          // kg/m^3
  Vector3D velocity = Vector3D(0, 0, 0);          // initial velocity of every vertex (m/s)
  Vector3D initialScale = Vector3D(1, 1, 1);      // initial per-axis scale about the center
  // "shape": "cylinder" uses these instead of size / cells / origin
  // (TetMesh::buildCylinder): "radius": r or [bottom, top], "height",
  // "rings", "layers", "base_center" (center of the bottom face).
  std::string shape = "box";
  double radiusBottom = 0.025, radiusTop = 0.025, height = 0.04;
  int rings = 5, layers = 8;
  Vector3D baseCenter = Vector3D(0, 0, 0);
  // Glue the bottom face to the plate (SoftBody::pin): it moves rigidly with
  // the plate instead of resting on it with friction.
  bool attachBottom = false;

  std::string solver = "static";  // "static", "mass_spring", or "xpbd"
  MassSpringParams massSpring;
  XPBDParams xpbd;

  Vector3D gravity = Vector3D(0, -9.8, 0);

  bool hasGround = true;
  double groundY = 0.0;
  double groundFriction = 0.5;  // Coulomb mu (static = kinetic)

  bool hasPlate = false;
  Vector3D plateCenter = Vector3D(0, 0.005, 0);
  Vector3D plateSize = Vector3D(0.25, 0.01, 0.25);
  double plateFriction = 0.6;
  PlateShake plateShake;

  bool hasCameraTarget = false;
  Vector3D cameraTarget;
  double cameraDistance = 0;  // 0: viewer default

  // Parses `path`, then applies overrides: each pair is a dotted key and a
  // JSON value, e.g. {"mass_spring.ks", "1000"} or {"solver", "\"static\""}
  // (a value that is not valid JSON is taken as a string). On failure returns
  // false and sets *error.
  bool load(const std::string &path, std::string *error,
            const std::vector<std::pair<std::string, std::string>> &overrides = {});

  TetMesh buildMesh() const;
  // Mesh + solver. Returns nullptr (and sets *error) for an unknown solver.
  std::unique_ptr<SoftBody> buildBody(std::string *error) const;
  // The scene's obstacles: the plate (if any), then the ground (if any).
  std::vector<std::unique_ptr<Collider>> buildColliders() const;

  // Every scene value after defaults and overrides, as a JSON object in the
  // scene-file format (for run.json, so a run can be reproduced exactly).
  std::string toJson() const;

  // True if the JSON file at `path` has a top-level "jello" object.
  static bool isJelloScene(const std::string &path);
};

} // namespace Jello

#endif // JELLO_SCENE_H
