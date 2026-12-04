#ifndef JELLO_SOFT_BODY_H
#define JELLO_SOFT_BODY_H

#include <memory>
#include <string>
#include <vector>

#include "colliders.h"
#include "tetMesh.h"

namespace Jello {

// Everything outside the body that a solver step needs.
struct SimContext {
  Vector3D gravity = Vector3D(0, -9.8, 0);
  double time = 0;  // simulated time at the start of the step (seconds)
  std::vector<const Collider *> colliders;
};

// One tunable solver parameter, so the viewer can build its controls without
// knowing which solver it has. Exactly one of the value pointers is set.
// Elastic potential energy of a body, split by the term it comes from (J).
// Each solver reports the energy its forces (mass-spring) or constraints
// (XPBD) are derived from, so the two are comparable at matched stiffness.
struct ElasticEnergy {
  double edges = 0;   // edge springs / distance constraints
  double volume = 0;  // per-tet volume penalty / volume constraints (0 if off)
};

struct SolverParam {
  std::string name;
  std::string units;
  double *value = nullptr;
  int *intValue = nullptr;
  bool *boolValue = nullptr;
  double minValue = 0;
};

// A deformable body on a tet mesh. Solvers (mass-spring, XPBD) subclass this.
// State is index-based: x[i], v[i], mass[i] belong to mesh().rest[i].
class SoftBody {
 public:
  SoftBody(const TetMesh &mesh, double density);
  virtual ~SoftBody() = default;

  virtual std::string name() const = 0;
  // Advance the state by one output frame (frameDt seconds). Solvers choose
  // their own substeps inside.
  virtual void step(double frameDt, const SimContext &ctx) = 0;
  // Back to the rest pose (scaled by initialScale), moving at initialVelocity.
  virtual void reset();
  // Parameters the viewer may edit live (pointers into the solver).
  virtual std::vector<SolverParam> params() { return {}; }
  // Elastic potential energy of the current pose (0 for a body without one).
  virtual ElasticEnergy elasticEnergy() const { return {}; }
  // Kinetic energy 1/2 sum m |v|^2 (J).
  double kineticEnergy() const;

  const TetMesh &mesh() const { return mesh_; }
  double density() const { return density_; }
  double totalMass() const;

  // Makes these vertices kinematic instead of simulated (invMass 0, mass kept
  // for the metrics): every substep they are put at their rest position plus
  // the displacement of the first KinematicPlate in ctx.colliders, moving
  // with its velocity (or held at rest if there is no plate). Glues the
  // jello's base to the plate, as in the calibration video.
  void pin(const std::vector<int> &ids);
  const std::vector<int> &pinned() const { return pinnedIds; }

  std::vector<Vector3D> x;       // positions
  std::vector<Vector3D> v;       // velocities
  std::vector<double> mass;      // lumped: each tet gives density * V / 4 to each vertex
  std::vector<double> invMass;   // 1 / mass (0 would mean pinned)
  Vector3D initialVelocity = Vector3D(0, 0, 0);  // every vertex, after reset()
  // reset() starts from the rest pose scaled per axis about the block's
  // center, so a body can start deformed (energy tests: a squashed block
  // released in zero gravity). (1, 1, 1) is the rest pose.
  Vector3D initialScale = Vector3D(1, 1, 1);

 protected:
  // Moves the pinned vertices to where the plate holds them at time t, and
  // sets their velocity too if v is given. Solvers call it after their
  // position update and again after contacts, so nothing else moves them.
  void applyPins(const SimContext &ctx, double t, std::vector<Vector3D> *v);

  TetMesh mesh_;
  double density_;
  std::vector<int> pinnedIds;
};

// Placeholder solver: holds the rest pose. Used to check the viewer and the
// export pipeline before the real solvers exist.
class StaticBody : public SoftBody {
 public:
  using SoftBody::SoftBody;
  std::string name() const override { return "static"; }
  void step(double, const SimContext &) override {}
};

} // namespace Jello

#endif // JELLO_SOFT_BODY_H
