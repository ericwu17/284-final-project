#ifndef JELLO_MASS_SPRING_BODY_H
#define JELLO_MASS_SPRING_BODY_H

#include "softBody.h"

namespace Jello {

struct MassSpringParams {
  double ks = 300;    // spring stiffness, N/m (same for every tet edge)
  double kd = 0.02;   // spring damping along the spring axis, N s/m
  int substeps = 100; // integration steps per output frame
  // Per-tet volume penalty E = 1/2 kv (V - V0)^2 / V0, i.e. a bulk-modulus-like
  // stiffness in Pa. Off by default so scenes written before the volume term
  // existed (drop_ms.json, Stage M1) keep their behavior; turn on with
  // "volume": true.
  double kv = 1e5;
  bool volume = false;
  // Mesh-independent springs. When edgeModulus > 0 it replaces ks and kd:
  // each edge gets k_e = edgeModulus * w_e and c_e = edgeViscosity * w_e,
  // w_e = (rest volume share of the edge) / L0^2 (TetMesh::edgeVolumeShares).
  // The same modulus then gives the same material on any mesh, so a value
  // calibrated on the cylinder carries over to the cube.
  double edgeModulus = 0;    // Pa
  double edgeViscosity = 0;  // Pa s
};

// Mass-spring soft body: one spring per tet edge (cell edges and face
// diagonals), an optional per-tet volume penalty, lumped masses,
// semi-implicit (symplectic) Euler:
//   v += h f / m,  x += h v,  then contacts.
// Explicit, so the time step h = frameDt / substeps must stay below about
// 2 / omega_max ~ 2 sqrt(m / k_eff): stiffer springs need more substeps.
class MassSpringBody : public SoftBody {
 public:
  MassSpringBody(const TetMesh &mesh, double density, const MassSpringParams &params);

  std::string name() const override { return "mass_spring"; }
  void step(double frameDt, const SimContext &ctx) override;
  std::vector<SolverParam> params() override;
  ElasticEnergy elasticEnergy() const override;

  MassSpringParams p;

 private:
  void substep(double h, double t, const SimContext &ctx);

  // Stiffness and damping of edge e (edgeModulus mode or the uniform ks, kd).
  double springK(size_t e) const { return p.edgeModulus > 0 ? p.edgeModulus * edgeWeight[e] : p.ks; }
  double springC(size_t e) const { return p.edgeModulus > 0 ? p.edgeViscosity * edgeWeight[e] : p.kd; }

  std::vector<double> restLength;  // one per mesh edge
  std::vector<double> edgeWeight;  // w_e = volume share / L0^2 (m), one per mesh edge
  std::vector<Vector3D> force;     // scratch, one per vertex
};

} // namespace Jello

#endif // JELLO_MASS_SPRING_BODY_H
