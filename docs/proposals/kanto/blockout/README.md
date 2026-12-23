# Akihabara · Where the sign comes into view

From the checkout root, run this command with Python 3.9 or later.

```sh
python3 docs/proposals/kanto/blockout/build.py
```

Open `output/akiba-blockout.html` directly in a recent browser. The page draws the geometry in perspective using a software depth buffer. It works offline without packages or a server. Japanese lettering uses the system fonts.

## Compare the same turn

1. At **JR South**, turn off lettering. From 1.65 m above the plaza, look slightly right past the arcade screen and four escalator flights. Find the entrance under the yellow louvers. Drag to look around or choose **Center view**.
2. Choose **Approach** at 439 m. Keep the forward view and compare **Before** at 454 m, **Turning** at 460 m and **After** at 473 m. The sign grows across the view and then disappears on the left. Can you choose the turn before reaching the paved frontage? The driver looks along the lane from 1.20 m up with a 90° horizontal field of view. Use the slider or arrow keys to check the rest of the 666.85 m route.
3. Use **Overview** to compare the four-lane avenue with local and service streets. **Market**, **Card lane** and **East side** are independent viewpoints. The 452 × 672 m frame shows a second option past Radio Kaikan. The slider follows the shorter station drive.

## What the drawing leaves open

The packer runs the [street plan](../streets/plan.py) checks and reads the footprint rings, elevations, street widths, aprons, rail spans, bollards and left-hand drive. The [game exporter](../streets/export.py) supplies pier positions and pedestrian barriers. Ground strips sample the source grade every meter. The street paint, flat curbs, shop details and supports are illustrative. The arcade bevel belongs to its projecting screen frame. Its building stays rectangular. The [exit sketch](../exit.svg) guides the original artwork.

**Beside namco** looks south from the paved turn at northing 107 m. The arcade and small shops are on the right, with café windows under the railway on the left. **Toward JR** looks back from northing 46 m. Turn around to see the crossing and signal at the southern T. The [New Akihabara Center frontage](https://smart-partner.prodig.co.jp/wp-content/uploads/2025/06/access-prodig-akihabara-03.jpg) ends the view, with the Kanda River behind the shops. At northing 108 m the lane turns west past a loading bay and Radio Kaikan to the junction at easting 42 m. Protected walks behind the rails at 99 and 112 m keep the storefronts and JR entrance pedestrian. Occupied bays block a shortcut across the tracks. **East side** faces [Yodobashi](../streets/yodobashi.md). Use **Overview** to compare its southwest curve, boarding island and north corners, the shops under Sobu and the raised Showa deck farther east.

The proposed 9 m between walls leaves a 5 m paved lane and two 2 m sidewalks. The posts, signal and display signs are visual cues. The study makes no claim about surveyed dimensions or real vehicle access. The [view from JR](https://smart-partner.prodig.co.jp/wp-content/uploads/2025/06/access-prodig-akihabara-02.jpg) and [hotel views](https://hotelmets.jp/akihabara/gallery.html) informed the street front. The stepped upper volumes stand in for the station and hotel silhouettes. Their positions over lower structures are a design choice. The clearance is a spatial reservation. A structural design remains open. All geometry and graphics are original.

Radio Center extends 11 m south of the Sobu deck, so awnings shade the front stalls. The map ends just beyond the bridge. The two ends of the drive occupy different lanes.

The East side, Overview and Driver views were rendered offline in headless Firefox on macOS at 1140 × 800. The page is a sightline study. It does not simulate driving or walking. For the actual contact and steering checks, use the [pilot routes](../streets/README.md#repeat-the-check). Ask a driver to choose the corner without lettering at 439 m before changing the sign size.
