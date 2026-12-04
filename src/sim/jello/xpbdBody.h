#ifndef JELLO_XPBD_BODY_H
#define JELLO_XPBD_BODY_H

#include "softBody.h"

namespace Jello {

struct XPBDParams {
  // Edge compliance alpha = 1 / stiffness (m/N). 1/300 is the same material as
  // the mass-spring default ks = 300 N/m; 0 makes every edge rigid.
  double edgeCompliance = 1.0 / 300.0;
  // Edge damping beta (N s/m): damps relative motion along each edge only,
  // the XPBD counterpart of the mass-spring kd.
  double edgeDamping = 0.02;
  int substeps = 100; // substeps per output frame, one constraint pass each
  // Per-tet volume constraint C = V - V0 with compliance V0 * volumeCompliance.
  // volumeCompliance = 1/kv (1/Pa) is the same energy as the mass-spring
  // penalty with stiffness kv; 0 makes every tet incompressible. Off by
  // default so scenes from before Stage X2 keep their behavior.
  double volumeCompliance = 1e-5;
  bool volume = false;
  // Mesh-independent edges, as MassSpringParams::edgeModulus: when > 0, edge
  // e gets compliance 1 / (edgeModulus * w_e) and damping edgeViscosity * w_e,
  // replacing edgeCompliance and edgeDamping. Same energy as the mass-spring
  // springs at the same modulus.
  double edgeModulus = 0;    // Pa
  double edgeViscosity = 0;  // Pa s
};

// XPBD soft body (Macklin, Mueller, Chentanez 2016) in the "small steps" form
// (Macklin et al. 2019): many substeps, one Gauss-Seidel pass over the
// constraints per substep, Lagrange multipliers reset every substep.
// Per substep h:
//   v += h g;  p = x;  x += h v;            predict
//   for each edge: C = |xa - xb| - L0        project distance constraints
//     dlambda = (-C - gamma gradC.(x - p)) / ((1 + gamma)(wa + wb) + alpha/h^2)
//     xa += wa dlambda n,  xb -= wb dlambda n,  gamma = alpha beta / h
//   push penetrating vertices out of colliders
//   v = (x - p) / h
// Then, if enabled, one pass over the tet volume constraints:
//   C = V - V0,  dlambda = -C / (sum_i w_i |grad_i V|^2 + alpha_t / h^2),
//   x_i += w_i dlambda grad_i V,  alpha_t = V0 * volumeCompliance.
// The update is a position projection, so it never diverges for any
// compliance >= 0 and any h; accuracy (not stability) depends on substeps.
class XPBDBody : public SoftBody {
 public:
  XPBDBody(const TetMesh &mesh, double density, const XPBDParams &params);

  std::string name() const override { return "xpbd"; }
  void step(double frameDt, const SimContext &ctx) override;
  std::vector<SolverParam> params() override;
  ElasticEnergy elasticEnergy() const override;

  XPBDParams p;

 private:
  void substep(double h, double t, const SimContext &ctx);
  void solveEdges(double h);
  void solveVolumes(double h);

  // Compliance (m/N) and damping (N s/m) of edge e.
  double edgeAlpha(size_t e) const {
    return p.edgeModulus > 0 ? 1.0 / (p.edgeModulus * edgeWeight[e]) : p.edgeCompliance;
  }
  double edgeBeta(size_t e) const { return p.edgeModulus > 0 ? p.edgeViscosity * edgeWeight[e] : p.edgeDamping; }

  std::vector<double> restLength;  // one per mesh edge
  std::vector<double> edgeWeight;  // w_e = volume share / L0^2 (m), one per mesh edge
  std::vector<Vector3D> prev;      // positions at the start of the substep
  bool forwardSweep = false;       // flips every substep
};

} // namespace Jello

#endif // JELLO_XPBD_BODY_H
