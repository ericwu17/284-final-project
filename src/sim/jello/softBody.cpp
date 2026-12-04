#include "softBody.h"

namespace Jello {

SoftBody::SoftBody(const TetMesh &mesh, double density) : mesh_(mesh), density_(density) {
  const int n = mesh_.numVerts();
  mass.assign(n, 0.0);
  for (size_t t = 0; t < mesh_.tets.size(); t++) {
    double share = density_ * mesh_.restVolumes[t] / 4.0;
    for (int i : mesh_.tets[t]) mass[i] += share;
  }
  invMass.resize(n);
  for (int i = 0; i < n; i++) invMass[i] = mass[i] > 0 ? 1.0 / mass[i] : 0.0;
  reset();
}

void SoftBody::reset() {
  x = mesh_.rest;
  if (initialScale.x != 1 || initialScale.y != 1 || initialScale.z != 1) {
    Vector3D center(0, 0, 0);
    for (const Vector3D &p : x) center += p;
    center /= (double)x.size();
    for (Vector3D &p : x) {
      Vector3D d = p - center;
      p = center + Vector3D(initialScale.x * d.x, initialScale.y * d.y, initialScale.z * d.z);
    }
  }
  v.assign(mesh_.numVerts(), initialVelocity);
}

void SoftBody::pin(const std::vector<int> &ids) {
  for (int i : ids) {
    pinnedIds.push_back(i);
    invMass[i] = 0;
  }
}

void SoftBody::applyPins(const SimContext &ctx, double t, std::vector<Vector3D> *vel) {
  if (pinnedIds.empty()) return;
  Vector3D offset(0, 0, 0), u(0, 0, 0);
  for (const Collider *c : ctx.colliders) {
    if (const auto *plate = dynamic_cast<const KinematicPlate *>(c)) {
      offset = plate->centerAt(t) - plate->center0;
      u = plate->velocityAt(t);
      break;
    }
  }
  for (int i : pinnedIds) {
    x[i] = mesh_.rest[i] + offset;
    if (vel) (*vel)[i] = u;
  }
}

double SoftBody::kineticEnergy() const {
  double e = 0;
  for (size_t i = 0; i < v.size(); i++) e += 0.5 * mass[i] * v[i].norm2();
  return e;
}

double SoftBody::totalMass() const {
  double m = 0;
  for (double mi : mass) m += mi;
  return m;
}

} // namespace Jello
