#include "tetMesh.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <sstream>
#include <unordered_map>

namespace Jello {

double tetVolume(const Vector3D &x0, const Vector3D &x1, const Vector3D &x2,
                 const Vector3D &x3) {
  return dot(x1 - x0, cross(x2 - x0, x3 - x0)) / 6.0;
}

void tetVolumeGradients(const Vector3D &x0, const Vector3D &x1, const Vector3D &x2,
                        const Vector3D &x3, Vector3D grad[4]) {
  const Vector3D e1 = x1 - x0, e2 = x2 - x0, e3 = x3 - x0;
  grad[1] = cross(e2, e3) / 6.0;
  grad[2] = cross(e3, e1) / 6.0;
  grad[3] = cross(e1, e2) / 6.0;
  grad[0] = -(grad[1] + grad[2] + grad[3]);
}

namespace {

// Cell corners are numbered c = dx + 2*dy + 4*dz, with dx, dy, dz in {0, 1}.
//
// Even cells (i+j+k even): the central tet uses the 4 corners with an odd
// number of set bits {1, 2, 4, 7}; each of the other 4 corners gets a corner
// tet with its 3 axis neighbors. Odd cells use the mirror image. On a shared
// face, both cells then pick the same diagonal, so the mesh is conforming.
// Vertex order here is arbitrary; buildGrid fixes the orientation.
const int EVEN_CELL_TETS[5][4] = {
    {0, 1, 2, 4}, {3, 1, 2, 7}, {5, 1, 4, 7}, {6, 2, 4, 7}, {1, 2, 4, 7}};
const int ODD_CELL_TETS[5][4] = {
    {1, 0, 3, 5}, {2, 0, 3, 6}, {4, 0, 5, 6}, {7, 3, 5, 6}, {0, 3, 5, 6}};

uint64_t edgeKey(int a, int b) {
  if (a > b) std::swap(a, b);
  return ((uint64_t)a << 32) | (uint32_t)b;
}

// Key for an unordered triangle. 21 bits per index (up to ~2M vertices).
uint64_t faceKey(int a, int b, int c) {
  int v[3] = {a, b, c};
  std::sort(v, v + 3);
  return ((uint64_t)v[0] << 42) | ((uint64_t)v[1] << 21) | (uint64_t)v[2];
}

// The 4 faces of a tet, each paired with the opposite vertex.
const int TET_FACES[4][4] = {{1, 2, 3, 0}, {0, 2, 3, 1}, {0, 1, 3, 2}, {0, 1, 2, 3}};

} // namespace

std::vector<std::array<int, 3>> boundaryFaces(const std::vector<Vector3D> &pos,
                                              const std::vector<std::array<int, 4>> &tets) {
  // Count every tet face, then collect the ones seen once, in tet order.
  std::unordered_map<uint64_t, int> faceCount;
  faceCount.reserve(tets.size() * 4);
  for (const auto &t : tets)
    for (const auto &f : TET_FACES) faceCount[faceKey(t[f[0]], t[f[1]], t[f[2]])]++;

  std::vector<std::array<int, 3>> out;
  for (const auto &t : tets) {
    for (const auto &f : TET_FACES) {
      int a = t[f[0]], b = t[f[1]], c = t[f[2]], opposite = t[f[3]];
      if (faceCount[faceKey(a, b, c)] != 1) continue;
      // Wind the triangle so its normal points away from the tet's 4th vertex.
      Vector3D n = cross(pos[b] - pos[a], pos[c] - pos[a]);
      if (dot(n, pos[opposite] - pos[a]) > 0) std::swap(b, c);
      out.push_back({a, b, c});
    }
  }
  return out;
}

void TetMesh::buildGrid(int nx_, int ny_, int nz_, const Vector3D &size_,
                        const Vector3D &origin_) {
  shape = "box";
  nx = nx_; ny = ny_; nz = nz_;
  size = size_; origin = origin_;
  rest.clear(); tets.clear();

  // Vertices, x fastest (matches vertexId).
  const Vector3D h(size.x / nx, size.y / ny, size.z / nz);
  rest.reserve((size_t)(nx + 1) * (ny + 1) * (nz + 1));
  for (int k = 0; k <= nz; k++)
    for (int j = 0; j <= ny; j++)
      for (int i = 0; i <= nx; i++)
        rest.push_back(origin + Vector3D(i * h.x, j * h.y, k * h.z));

  // Tets, 5 per cell, flipped to positive orientation where needed.
  tets.reserve((size_t)5 * nx * ny * nz);
  for (int k = 0; k < nz; k++) {
    for (int j = 0; j < ny; j++) {
      for (int i = 0; i < nx; i++) {
        int corner[8];
        for (int c = 0; c < 8; c++)
          corner[c] = vertexId(i + (c & 1), j + ((c >> 1) & 1), k + ((c >> 2) & 1));
        const int(*pattern)[4] = ((i + j + k) % 2 == 0) ? EVEN_CELL_TETS : ODD_CELL_TETS;
        for (int t = 0; t < 5; t++) {
          std::array<int, 4> tet = {corner[pattern[t][0]], corner[pattern[t][1]],
                                    corner[pattern[t][2]], corner[pattern[t][3]]};
          if (tetVolume(rest[tet[0]], rest[tet[1]], rest[tet[2]], rest[tet[3]]) < 0)
            std::swap(tet[2], tet[3]);
          tets.push_back(tet);
        }
      }
    }
  }

  topVerts.clear(); bottomVerts.clear();
  for (int k = 0; k <= nz; k++) {
    for (int i = 0; i <= nx; i++) {
      topVerts.push_back(vertexId(i, ny, k));
      bottomVerts.push_back(vertexId(i, 0, k));
    }
  }
  frontEdge = {vertexId(0, ny, nz), vertexId(nx, ny, nz)};

  finishBuild();
}

void TetMesh::buildCylinder(int rings, int layers, double rBottom, double rTop, double height,
                            const Vector3D &baseCenter) {
  shape = "cylinder";
  nx = nz = 2 * rings; ny = layers;
  const double rMax = std::max(rBottom, rTop);
  size = Vector3D(2 * rMax, height, 2 * rMax);
  origin = baseCenter - Vector3D(rMax, 0, rMax);
  rest.clear(); tets.clear();

  // One disk: ring 0 is the center, ring i has 6i vertices at angles
  // 2 pi m / (6i), radius i / rings (unit outer radius). Disk index d.
  std::vector<double> diskR, diskTheta;
  std::vector<int> ringStart(rings + 2, 0);
  diskR.push_back(0); diskTheta.push_back(0);
  ringStart[1] = 1;
  for (int i = 1; i <= rings; i++) {
    for (int m = 0; m < 6 * i; m++) {
      diskR.push_back((double)i / rings);
      diskTheta.push_back(2 * M_PI * m / (6 * i));
    }
    ringStart[i + 1] = ringStart[i] + 6 * i;
  }
  const int nd = (int)diskR.size();  // 1 + 3 rings (rings + 1)

  // Disk triangles: a fan around the center, then each annulus between rings
  // i-1 and i stitched as a strip: walk both rings from angle 0 and, in each
  // quad (inner p, p+1; outer q, q+1), take the shorter diagonal. That rule
  // is mirror symmetric (unlike advancing whichever ring's next vertex comes
  // first), so every 60-degree sector is symmetric about its middle.
  auto diskPos = [&](int d) {
    return std::array<double, 2>{diskR[d] * std::cos(diskTheta[d]), diskR[d] * std::sin(diskTheta[d])};
  };
  auto dist2 = [&](int a, int b) {
    auto pa = diskPos(a), pb = diskPos(b);
    return (pa[0] - pb[0]) * (pa[0] - pb[0]) + (pa[1] - pb[1]) * (pa[1] - pb[1]);
  };
  std::vector<std::array<int, 3>> diskTris;
  for (int i = 1; i <= rings; i++) {
    const int nIn = i == 1 ? 1 : 6 * (i - 1), nOut = 6 * i;
    const int in0 = ringStart[i - 1], out0 = ringStart[i];
    if (i == 1) {
      for (int m = 0; m < nOut; m++) diskTris.push_back({0, out0 + m, out0 + (m + 1) % nOut});
      continue;
    }
    int p = 0, q = 0;
    while (p < nIn || q < nOut) {
      bool advanceOut;
      if (p == nIn) advanceOut = true;
      else if (q == nOut) advanceOut = false;
      else
        advanceOut = dist2(in0 + p % nIn, out0 + (q + 1) % nOut) <=
                     dist2(in0 + (p + 1) % nIn, out0 + q % nOut);
      if (advanceOut) {
        diskTris.push_back({in0 + p % nIn, out0 + q % nOut, out0 + (q + 1) % nOut});
        q++;
      } else {
        diskTris.push_back({in0 + p % nIn, out0 + q % nOut, in0 + (p + 1) % nIn});
        p++;
      }
    }
  }

  // Vertices, layer by layer (vertex id = layer * nd + disk index).
  rest.reserve((size_t)nd * (layers + 1));
  for (int j = 0; j <= layers; j++) {
    double s = (double)j / layers;
    double R = rBottom + (rTop - rBottom) * s;
    for (int d = 0; d < nd; d++)
      rest.push_back(baseCenter + Vector3D(R * diskR[d] * std::cos(diskTheta[d]), height * s,
                                           R * diskR[d] * std::sin(diskTheta[d])));
  }

  // Prisms -> 3 tets. With the triangle's vertices ordered a < b < c, the
  // quad-face diagonals are a1-b0, b1-c0, a1-c0 (top of the lower vertex to
  // the bottom of the higher one), which gives
  //   (a0 b0 c0 a1), (a1 b0 c0 b1), (a1 b1 c1 c0).
  // The order is by key = (ring, |m mod 2i - i|), not by index. It only has
  // to be strict within each triangle (adjacent vertices never share a key)
  // and the same for both prisms sharing a quad face. This key is unchanged
  // by a 120-degree rotation (m -> m + 2i) and by the mirrors through the
  // 60-degree sector boundaries (m -> -m), so the mesh has the symmetry of an
  // equilateral triangle (D3) about its axis. Then (1) its sideways stiffness
  // is the same in every direction and (2) sway does not couple to twist.
  // With plain index order the split favors one direction, and a push along
  // x slowly turns into a sway along z; with a rotation-only symmetric order
  // the mesh is slightly chiral, and the sway slowly turns into twisting.
  std::vector<long> key(nd);
  key[0] = 0;
  for (int i = 1; i <= rings; i++)
    for (int m = 0; m < 6 * i; m++) key[ringStart[i] + m] = (long)i * 1000000 + std::abs(m % (2 * i) - i);
  tets.reserve((size_t)3 * diskTris.size() * layers);
  for (int j = 0; j < layers; j++) {
    for (auto tri : diskTris) {
      std::sort(tri.begin(), tri.end(), [&](int u, int v) { return key[u] < key[v]; });
      const int a0 = j * nd + tri[0], b0 = j * nd + tri[1], c0 = j * nd + tri[2];
      const int a1 = a0 + nd, b1 = b0 + nd, c1 = c0 + nd;
      const std::array<int, 4> prism[3] = {{a0, b0, c0, a1}, {a1, b0, c0, b1}, {a1, b1, c1, c0}};
      for (auto tet : prism) {
        if (tetVolume(rest[tet[0]], rest[tet[1]], rest[tet[2]], rest[tet[3]]) < 0)
          std::swap(tet[2], tet[3]);
        tets.push_back(tet);
      }
    }
  }

  topVerts.clear(); bottomVerts.clear();
  for (int d = 0; d < nd; d++) {
    bottomVerts.push_back(d);
    topVerts.push_back(layers * nd + d);
  }
  // Outer ring of the top disk: m = 3 rings is angle pi (-x), m = 0 is angle 0 (+x).
  const int outer = ringStart[rings];
  frontEdge = {layers * nd + outer + 3 * rings, layers * nd + outer};

  finishBuild();
}

void TetMesh::finishBuild() {
  restVolumes.clear(); edges.clear(); surfaceTris.clear(); surfaceVerts.clear();
  restVolumes.reserve(tets.size());
  for (const auto &t : tets)
    restVolumes.push_back(tetVolume(rest[t[0]], rest[t[1]], rest[t[2]], rest[t[3]]));

  // Unique edges, in ascending (a, b) order.
  std::vector<uint64_t> edgeKeys;
  edgeKeys.reserve(tets.size() * 6);
  for (const auto &t : tets)
    for (int a = 0; a < 4; a++)
      for (int b = a + 1; b < 4; b++) edgeKeys.push_back(edgeKey(t[a], t[b]));
  std::sort(edgeKeys.begin(), edgeKeys.end());
  edgeKeys.erase(std::unique(edgeKeys.begin(), edgeKeys.end()), edgeKeys.end());
  edges.reserve(edgeKeys.size());
  for (uint64_t key : edgeKeys) edges.push_back({(int)(key >> 32), (int)(key & 0xffffffffu)});

  surfaceTris = boundaryFaces(rest, tets);

  for (const auto &tri : surfaceTris)
    for (int v : tri) surfaceVerts.push_back(v);
  std::sort(surfaceVerts.begin(), surfaceVerts.end());
  surfaceVerts.erase(std::unique(surfaceVerts.begin(), surfaceVerts.end()), surfaceVerts.end());
}

std::vector<double> TetMesh::edgeVolumeShares() const {
  std::vector<double> share(edges.size(), 0.0);
  auto index = [&](int a, int b) {
    if (a > b) std::swap(a, b);
    std::array<int, 2> key = {a, b};
    return std::lower_bound(edges.begin(), edges.end(), key) - edges.begin();
  };
  for (size_t t = 0; t < tets.size(); t++)
    for (int a = 0; a < 4; a++)
      for (int b = a + 1; b < 4; b++) share[index(tets[t][a], tets[t][b])] += restVolumes[t] / 6.0;
  return share;
}

double TetMesh::volume(const std::vector<Vector3D> &x) const {
  double v = 0;
  for (const auto &t : tets) v += tetVolume(x[t[0]], x[t[1]], x[t[2]], x[t[3]]);
  return v;
}

double TetMesh::surfaceVolume(const std::vector<Vector3D> &x) const {
  // Sum of signed volumes of tets formed by each face and the origin.
  double v = 0;
  for (const auto &tri : surfaceTris) v += dot(x[tri[0]], cross(x[tri[1]], x[tri[2]])) / 6.0;
  return v;
}

namespace {

// Closed, consistently wound, outward 2-manifold with Euler characteristic 2.
// Outward is tested against the bounding-box center, so it assumes a convex
// solid (true for the box and the frustum).
void checkClosedSurface(const TetMesh &m, MeshCheck &r) {
  auto expect = [&](bool ok, const std::string &what) {
    if (!ok) r.failures.push_back(what);
  };
  // Every directed edge appears exactly once, and so does its reverse.
  std::unordered_map<uint64_t, int> directed;  // (a << 32 | b) -> count
  for (const auto &tri : m.surfaceTris)
    for (int e = 0; e < 3; e++)
      directed[((uint64_t)tri[e] << 32) | (uint32_t)tri[(e + 1) % 3]]++;
  bool manifold = true;
  for (const auto &kv : directed) {
    uint64_t a = kv.first >> 32, b = kv.first & 0xffffffffu;
    auto rev = directed.find((b << 32) | a);
    if (kv.second != 1 || rev == directed.end() || rev->second != 1) manifold = false;
  }
  expect(manifold, "surface is not a closed, consistently wound 2-manifold");

  long surfaceEdges = (long)directed.size() / 2;
  r.eulerCharacteristic = (int)((long)m.surfaceVerts.size() - surfaceEdges + (long)m.surfaceTris.size());
  expect(r.eulerCharacteristic == 2, "surface Euler characteristic != 2");

  Vector3D center = m.origin + 0.5 * m.size;
  bool outward = true;
  for (const auto &tri : m.surfaceTris) {
    const Vector3D &a = m.rest[tri[0]], &b = m.rest[tri[1]], &c = m.rest[tri[2]];
    Vector3D n = cross(b - a, c - a);
    if (dot(n, (a + b + c) / 3.0 - center) <= 0) outward = false;
  }
  expect(outward, "a surface triangle faces inward");
}

} // namespace

MeshCheck checkGridMesh(const TetMesh &m) {
  MeshCheck r;
  auto expect = [&](bool ok, const std::string &what) {
    if (!ok) r.failures.push_back(what);
  };
  auto num = [](double v) { std::ostringstream s; s << v; return s.str(); };

  const long nx = m.nx, ny = m.ny, nz = m.nz;
  const long V = (long)m.rest.size(), T = (long)m.tets.size();

  // Counts.
  expect(V == (nx + 1) * (ny + 1) * (nz + 1), "vertex count");
  expect(T == 5 * nx * ny * nz, "tet count != 5 per cell");
  // Cell edges plus exactly one diagonal per lattice face (conforming split, no body diagonals).
  long axisEdges = nx * (ny + 1) * (nz + 1) + (nx + 1) * ny * (nz + 1) + (nx + 1) * (ny + 1) * nz;
  long latticeFaces = nx * ny * (nz + 1) + nx * (ny + 1) * nz + (nx + 1) * ny * nz;
  expect((long)m.edges.size() == axisEdges + latticeFaces,
         "edge count " + num(m.edges.size()) + " != " + num(axisEdges + latticeFaces) +
             " (non-conforming face diagonals?)");
  expect((long)m.surfaceTris.size() == 4 * (nx * ny + ny * nz + nz * nx),
         "surface triangle count " + num(m.surfaceTris.size()));
  long interior = std::max(0L, nx - 1) * std::max(0L, ny - 1) * std::max(0L, nz - 1);
  expect((long)m.surfaceVerts.size() == V - interior, "surface vertex count");

  // Volumes.
  double boxVolume = m.size.x * m.size.y * m.size.z;
  double cellVolume = boxVolume / (nx * ny * nz);
  r.minTetVolume = 1e300; r.maxTetVolume = -1e300;
  for (size_t t = 0; t < m.tets.size(); t++) {
    r.minTetVolume = std::min(r.minTetVolume, m.restVolumes[t]);
    r.maxTetVolume = std::max(r.maxTetVolume, m.restVolumes[t]);
  }
  expect(r.minTetVolume > 0, "a tet has non-positive volume");
  // In the 5-tet split, corner tets are 1/6 of a cell and the central tet 1/3.
  expect(std::abs(r.minTetVolume - cellVolume / 6) < 1e-9 * cellVolume &&
             std::abs(r.maxTetVolume - cellVolume / 3) < 1e-9 * cellVolume,
         "tet volumes are not cell/6 and cell/3");
  double tetSum = m.volume(m.rest);
  r.volumeRelError = std::abs(tetSum - boxVolume) / boxVolume;
  expect(r.volumeRelError < 1e-10, "sum of tet volumes != box volume");
  r.surfaceVolumeRelError = std::abs(m.surfaceVolume(m.rest) - tetSum) / boxVolume;
  expect(r.surfaceVolumeRelError < 1e-10, "surface (divergence) volume != tet volume");

  checkClosedSurface(m, r);
  return r;
}

MeshCheck checkCylinderMesh(const TetMesh &m, int rings, int layers, double rBottom, double rTop,
                            double height) {
  MeshCheck r;
  auto expect = [&](bool ok, const std::string &what) {
    if (!ok) r.failures.push_back(what);
  };
  auto num = [](double v) { std::ostringstream s; s << v; return s.str(); };

  // Counts: a disk has 1 + 3 n (n + 1) vertices and 6 n^2 triangles.
  const long nd = 1 + 3L * rings * (rings + 1), nt = 6L * rings * rings;
  expect((long)m.rest.size() == nd * (layers + 1), "vertex count");
  expect((long)m.tets.size() == 3 * nt * layers, "tet count != 3 per prism");
  // Surface: both disks, plus 2 triangles per outer-ring quad per layer.
  expect((long)m.surfaceTris.size() == 2 * nt + 2L * 6 * rings * layers,
         "surface triangle count " + num(m.surfaceTris.size()));
  expect((long)m.surfaceVerts.size() == 2 * nd + (layers - 1) * 6L * rings, "surface vertex count");

  // Volumes: the outer ring is a regular N-gon, N = 6 rings, scaled linearly
  // with height, so the solid is a polygonal frustum.
  const int N = 6 * rings;
  const double aUnit = 0.5 * N * std::sin(2 * M_PI / N);  // N-gon area per r^2
  const double Ab = aUnit * rBottom * rBottom, At = aUnit * rTop * rTop;
  const double exact = height / 3 * (Ab + At + std::sqrt(Ab * At));
  r.minTetVolume = 1e300; r.maxTetVolume = -1e300;
  for (double v : m.restVolumes) {
    r.minTetVolume = std::min(r.minTetVolume, v);
    r.maxTetVolume = std::max(r.maxTetVolume, v);
  }
  expect(r.minTetVolume > 0, "a tet has non-positive volume");
  double tetSum = m.volume(m.rest);
  r.volumeRelError = std::abs(tetSum - exact) / exact;
  expect(r.volumeRelError < 1e-10, "sum of tet volumes != polygonal frustum volume");
  r.surfaceVolumeRelError = std::abs(m.surfaceVolume(m.rest) - tetSum) / exact;
  expect(r.surfaceVolumeRelError < 1e-10, "surface (divergence) volume != tet volume");

  // Every surface vertex is on the true boundary: bottom, top, or outer ring.
  const double y0 = m.origin.y;
  const Vector3D axis = m.origin + Vector3D(0.5 * m.size.x, 0, 0.5 * m.size.z);
  bool onBoundary = true;
  for (int v : m.surfaceVerts) {
    const Vector3D &p = m.rest[v];
    double s = (p.y - y0) / height;
    double R = rBottom + (rTop - rBottom) * s;
    double rho = std::hypot(p.x - axis.x, p.z - axis.z);
    bool cap = std::abs(s) < 1e-12 || std::abs(s - 1) < 1e-12;
    if (!cap && std::abs(rho - R) > 1e-12 * std::max(1.0, R)) onBoundary = false;
  }
  expect(onBoundary, "a surface vertex is inside the solid (non-conforming split?)");

  checkClosedSurface(m, r);
  return r;
}

} // namespace Jello
