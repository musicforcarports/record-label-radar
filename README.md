# Record Label Radar

Each label or publication has its own independent RSS feed. Choose any of the 10 music labels or expand the comedy section for 7 more sources. There is no combined feed.

[Open the feed directory](https://musicforcarports.github.io/record-label-radar/) · [Check the latest run](https://github.com/musicforcarports/record-label-radar/actions)

## Install this update once

1. Unzip the download. Open [Upload files on the existing main branch](https://github.com/musicforcarports/record-label-radar/upload/main).
2. Drag the three files and the `tests` folder together into the upload area. The list should show `update.py`, `sources.json`, `README.md` and `tests/test_update.py` at those exact paths. If you see a folder name in front of all four paths, remove the uploads and drag the contents of that folder instead.
3. Commit the changes to `main`. The existing Update Record Label Radar workflow runs on this change and remains scheduled every six hours. Leave the existing workflow, requirements and public folder in place.
4. After both update and deploy succeed, open the directory and select **Copy RSS** beside each label you want. Paste one URL at a time into Manual Play’s RSS source field. If your browser blocks clipboard access, the page selects the address for manual copying.
5. Remove your previous Record Label Radar subscriptions from Manual Play. The update retires `feed.xml` and `comedy.xml`. Existing subscriptions cannot switch themselves to a particular label. Analog Africa remains a separate subscription outside this project.

## Individual addresses

Each address becomes available after the first successful deployment.

### Music

- **Blue Note**  
  https://musicforcarports.github.io/record-label-radar/blue-note.xml
- **Captured Tracks**  
  https://musicforcarports.github.io/record-label-radar/captured-tracks.xml
- **Drag City**  
  https://musicforcarports.github.io/record-label-radar/drag-city.xml
- **Flying Nun Records**  
  https://musicforcarports.github.io/record-label-radar/flying-nun.xml
- **Grapefruit Records**  
  https://musicforcarports.github.io/record-label-radar/grapefruit.xml
- **Numero Group**  
  https://musicforcarports.github.io/record-label-radar/numero-group.xml
- **Omnivore Recordings**  
  https://musicforcarports.github.io/record-label-radar/omnivore.xml
- **Slumberland Records**  
  https://musicforcarports.github.io/record-label-radar/slumberland.xml
- **Sundazed**  
  https://musicforcarports.github.io/record-label-radar/sundazed.xml
- **Tompkins Square**  
  https://musicforcarports.github.io/record-label-radar/tompkins-square.xml

### Comedy

- **800 Pound Gorilla**  
  https://musicforcarports.github.io/record-label-radar/800-pound-gorilla.xml
- **Aspecialthing Records**  
  https://musicforcarports.github.io/record-label-radar/aspecialthing.xml
- **Blonde Medicine**  
  https://musicforcarports.github.io/record-label-radar/blonde-medicine.xml
- **Monkey Barrel Records**  
  https://musicforcarports.github.io/record-label-radar/monkey-barrel.xml
- **PGF Records**  
  https://musicforcarports.github.io/record-label-radar/pgf.xml
- **Stand Up! Records**  
  https://musicforcarports.github.io/record-label-radar/stand-up.xml
- **The Comedy Bureau**  
  https://musicforcarports.github.io/record-label-radar/comedy-bureau.xml

## How updates work

The generator reads label catalogs and publication feeds, then writes a separate RSS 2.0 file for each source. Each feed shows up to 20 distinct titles. A first scan can include older records. For listings without dates the timestamp records first discovery. Availability in a music service and matching in Manual Play can vary.

The cache keeps up to 200 entries per selected source and reuses existing IDs and discovery dates when links match. Entries from the previous configuration are separated by source. New catalog data replaces legacy news and shop listings in the visible feed. Each source retains its previous entries during temporary outages. If a feed has never returned entries, its card shows a notice. Expand any card for the source link, feed address, recent titles and any collection error.

To check a build locally in a copy of the repository, install the existing dependencies with `python -m pip install -r requirements.txt`. Run `python -m unittest discover -s tests` for offline tests or `python update.py` to fetch the sources and rebuild the site. The generator uses the configured SITE_URL or the repository’s GitHub Pages address. The public/status.json file records the count and last error for each source.
