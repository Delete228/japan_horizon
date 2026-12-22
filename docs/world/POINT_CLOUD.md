# Airborne elevations in Akihabara

[World viewer](../../tools/world-store/README.md) · [Railway evidence](RAILWAYS.md) · [Test window](AKIHABARA.md) · [Longitudinal profiles](PROFILES.md)

At Sōbu × Chūō-dōri, the four combinations of two tracks and two street centerlines gave **16.92–17.05 m** in the Tokyo airborne survey. These are elevations in the LAS files. The returns could hit ballast, a train, a canopy or another surface. The underside of the viaduct and the available space for a car remain unknown.

| Track way | Street way | Elevation in the dominant band | Returns in band / in circle |
| --- | --- | ---: | ---: |
| 1410539132 | 1410539135 | 16.93 m | 385 / 513 |
| 1410539132 | 1410539139 | 17.05 m | 267 / 347 |
| 1410539134 | 1410539135 | 16.92 m | 335 / 467 |
| 1410539134 | 1410539139 | 17.05 m | 266 / 360 |

The first row is near 35.698539° N, 139.771199° E. In the same [OSM sample](RAILWAYS.md#evidence-in-the-pilot), 65 of 87 elevated track–street intersections had dominant local bands across four sheets. After screening along each centerline, 60 had support from a sequence of nearby observations. At way 211381294 × 367360994 the dominant return was just 3.52 m. A return near street level needs review even if most points agree. Keep the samples independent of the rendered track and check survey dates and vertical references before comparing with CityGML.

## Airborne sections

A section follows the local street or second track at a crossing. It spans **20 m on either side** and includes returns within 1 m of that axis. The horizontal coordinate is signed distance along the axis in meters. The vertical coordinate is original LAS elevation. Each section shows up to 350 returns sampled evenly by rank in distance order. Outliers remain eligible. A profile can show stacked returns even when no single band dominates at its center.

Sections read the four local cell indexes where available. A strip can cross a sheet boundary or stop short at a coverage edge. Missing points do not prove an opening. In the pilot, all 87 elevated track–street candidates and 49 track–track candidates had at least one return in the strip. At the first Sōbu crossing above, the section samples extend from around 3.4 m near the two ends to over 22 m in the middle. Inspect overhead wires, moving objects and nearby roofs before assigning a surface.

## Central bands and cache

- For central bands at plan crossings the desktop viewer samples elevated track–street candidates within four **400 × 300 m** sheets. The same circular sampler checks positions along the selected streets and elevated railway ways. It skips circles that cross a sheet boundary. Blank results also occur outside the pilot, when offline without a cache, with sparse returns or where several surfaces compete.
- Project the intersection to JGD2011 Japan Plane Rectangular CS IX using the [transverse Mercator series](https://pubs.usgs.gov/publication/pp1395) near its origin. Treat OSM longitude and latitude as coincident with the survey coordinates for this preview. The overlay has no epoch correction. The LAS records store east, north and elevation at millimeter resolution. Display precision does not imply survey accuracy.
- Gather all returns within **1.5 m** of the crossing in plan. Require at least 20. If at least 65% lie within ±0.25 m of the median, report the median of that band. These are review thresholds. Show up to 80 evenly spaced records in cell traversal order from the whole circle, including outliers. Point offsets are east and north in meters, with absolute LAS elevation.
- On the first online selection touching a pilot sheet, fetch its original ZIP and verify its size and SHA-256. All four sheets together transfer about 443 MB. The original archives and the derived 5 m cell indexes take about 608 MiB under the local store’s `tokyo-lidar/` folder. Each index includes `source.json`. Keep this cache outside Git. To rebuild an index from a verified archive, move its `*.cells.zip` out of the folder before starting the viewer.

## Credits

Japan Horizon sampled and binned the [Tokyo Metropolitan Government Bureau of Digital Services, Tokyo Digital Twin 23 wards point clouds](https://catalog.data.metro.tokyo.lg.jp/dataset/t000029d0000000024), released in [2024](https://www.metro.tokyo.lg.jp/information/press/2024/10/2024103126) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The release year does not establish the flight date. We obtained sheets `09LD1815`, `09LD1816`, `09LD1825` and `09LD1826` on December 20, 2026 from AIGID’s [Japan Prefectures, 3D Point Cloud Data on AWS](https://registry.opendata.aws/japan_pointcloud/), following the [archive layout](https://github.com/aigidjp/opendata_japan_pointcloud). Intersection positions are derived from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under the ODbL.
