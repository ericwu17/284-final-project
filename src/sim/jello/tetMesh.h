#ifndef JELLO_TET_MESH_H
#define JELLO_TET_MESH_H

#include <array>
#include <string>
#include <vector>

#include "CGL/vector3D.h"

namespace Jello {

using CGL::Vector3D;

// Signed volume of the tet (x0, x1, x2, x3):
//   V = (1/6) (x1 - x0) . ((x2 - x0) x (x3 - x0))
// Positive when (x1 - x0, x2 - x0, x3 - x0) is a right-handed frame.
double tetVolume(const Vector3D &x0, const Vector3D &x1, const Vector3D &x2,
                 const Vector3D &x3);

// Gradients of tetVolume with respect to each vertex:
//   grad1 = (1/6) (x2 - x0) x (x3 - x0)
//   grad2 = (1/6) (x3 - x0) x (x1 - x0)
//   grad3 = (1/6) (x1 - x0) x (x2 - x0)
//   grad0 = -(grad1 + grad2 + grad3)
// Each points away from the opposite face, with length (face area) / 3.
void tetVolumeGradients(const Vector3D &x0, const Vector3D &x1, const Vector3D &x2,
                        const Vector3D &x3, Vector3D grad[4]);

// Faces that belong to exactly one tet in `tets`, wound counter-clockwise when
// seen from outside (normal points away from the tet's 4th vertex at `pos`).
// For a full mesh this is the boundary surface; for a subset of tets (e.g. a
// cutaway) it is the surface of that subset. Output follows tet order, so it
// is deterministic.
std::vector<std::array<int, 3>> boundaryFaces(const std::vector<Vector3D> &pos,
                                              const std::vector<std::array<int, 4>> &tets);

// A tetrahedral mesh of a box, built on a regular grid.
//
// Every grid cell is split into 5 tets: 4 corner tets plus 1 central tet.
// The split is mirrored between neighboring cells (by the parity of i+j+k) so
// the face diagonals of neighboring cells match and the mesh is conforming.
// Edges are the cell edges plus one diagonal per cell face; there are no body
// diagonals. 8x8x8 cells give 729 vertices and 2,560 tets.
//
// All indices refer to `rest` (and to any same-sized array of current
// positions), so solvers can use them directly.
//
// buildCylinder makes a (possibly tapered) cylinder instead; see below. Code
// that must work for both shapes uses topVerts / bottomVerts / frontEdge and
// size / origin (the rest bounding box), not the grid indices.
struct TetMesh {
  std::string shape = "box";  // "box" (buildGrid) or "cylinder" (buildCylinder)
  // Grid the mesh was built from. For a cylinder: nx = nz = 2 * rings (cells
  // across a diameter), ny = layers; only for display.
  int nx = 0, ny = 0, nz = 0;
  Vector3D size;    // rest bounding-box side lengths (meters)
  Vector3D origin;  // minimum corner of the rest bounding box

  std::vector<Vector3D> rest;                   // rest position of each vertex
  std::vector<std::array<int, 4>> tets;         // all positively oriented
  std::vector<double> restVolumes;              // one per tet
  std::vector<std::array<int, 2>> edges;        // unique, edge[0] < edge[1]
  std::vector<std::array<int, 3>> surfaceTris;  // boundary faces, counter-clockwise seen from outside
  std::vector<int> surfaceVerts;                // vertices used by surfaceTris, ascending
  std::vector<int> topVerts;                    // vertices on the top face (max y) at rest
  std::vector<int> bottomVerts;                 // vertices on the bottom face (min y) at rest
  // Two top-face vertices whose rest direction is +x (b - a), for the yaw /
  // tilt metric.
  std::array<int, 2> frontEdge = {0, 0};

  void buildGrid(int nx, int ny, int nz, const Vector3D &size, const Vector3D &origin);

  // A cylinder (or a frustum, if rBottom != rTop) standing on its base, axis
  // along +y, base centered at baseCenter. Each horizontal layer is a disk of
  // `rings` concentric rings (ring i has 6i vertices, like a hexagonal grid
  // bent onto circles; triangles stay close to equilateral, with no slivers),
  // and the radius varies linearly from rBottom to rTop over `layers` layers.
  // Every triangular prism between two layers is split into 3 tets. The split
  // is chosen from the global vertex order (each quad face's diagonal joins
  // the top of its lower-index edge vertex to the bottom of the higher one),
  // so neighboring prisms agree and the mesh is conforming.
  void buildCylinder(int rings, int layers, double rBottom, double rTop, double height,
                     const Vector3D &baseCenter);

  int numVerts() const { return (int)rest.size(); }
  int vertexId(int i, int j, int k) const { return i + (nx + 1) * (j + (ny + 1) * k); }

  // Sum of signed tet volumes at positions x (x.size() == numVerts()).
  double volume(const std::vector<Vector3D> &x) const;
  // Volume enclosed by surfaceTris at positions x, by the divergence theorem.
  // Equals volume(x) whenever the surface is closed and outward-wound.
  double surfaceVolume(const std::vector<Vector3D> &x) const;

  // Rest volume attributed to each edge (same order as `edges`): every tet
  // gives 1/6 of its volume to each of its 6 edges, so the shares sum to the
  // total volume. A spring of stiffness E * share / L0^2 then stores
  // 1/2 E (strain)^2 share, so the springs' energy density, and with it the
  // material, does not depend on mesh resolution or shape ("edge_modulus").
  std::vector<double> edgeVolumeShares() const;

 private:
  // Shared tail of the builders: rest volumes, edges, surface.
  void finishBuild();
};

// Structural checks for a mesh built by TetMesh::buildGrid: counts, volumes,
// conformity, and that the surface is a closed, outward-wound 2-manifold.
// The path tracer's inside/outside test depends on that last property.
struct MeshCheck {
  std::vector<std::string> failures;  // empty means every check passed
  // Summary numbers, for the selftest table.
  double volumeRelError = 0;
  double surfaceVolumeRelError = 0;
  double minTetVolume = 0, maxTetVolume = 0;
  int eulerCharacteristic = 0;
};
MeshCheck checkGridMesh(const TetMesh &mesh);

// The same checks for TetMesh::buildCylinder, with its own counts: tet
// volumes sum to the exact volume of the polygonal frustum, the surface is a
// closed outward-wound 2-manifold, and the surface vertices are exactly the
// outer ring plus the top and bottom disks.
MeshCheck checkCylinderMesh(const TetMesh &mesh, int rings, int layers, double rBottom,
                            double rTop, double height);

} // namespace Jello

#endif // JELLO_TET_MESH_H
