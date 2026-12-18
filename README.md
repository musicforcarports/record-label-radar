# Record Label Radar

[Choose a feed](https://musicforcarports.github.io/record-label-radar/) · [Jazz Radar](https://musicforcarports.github.io/record-label-radar/jazz.xml) · [New Comedy Albums](https://musicforcarports.github.io/record-label-radar/comedy.xml) · [Workflow runs](https://github.com/musicforcarports/record-label-radar/actions)

## Update from an iPhone or computer

1. Download and unzip this package in the Files app (tap the ZIP).
2. In Safari, open [Upload files on main](https://github.com/musicforcarports/record-label-radar/upload/main).
3. Choose the **update.py** and **README.md** files in the extracted folder. Confirm their paths are at the repository root, then commit the changes.
4. The updated offline test is also included in the tests folder. If you maintain the repository tests, open [Upload into tests](https://github.com/musicforcarports/record-label-radar/upload/main/tests), choose **test_update.py** inside the extracted tests folder, and commit. If your workflow runs tests before deployment, update this file as well before rerunning it.
5. Check the [Actions tab](https://github.com/musicforcarports/record-label-radar/actions) for a successful update and Pages deploy. Refresh the [feed directory](https://musicforcarports.github.io/record-label-radar/) to see the album count.

Do not delete or replace the existing sources.json, radar-starter.json, requirements.txt, public cache, or workflow files. This is an incremental update. The same comedy.xml address will continue working in Manual Play; no subscription change is needed.

## Choose your stations

**Shortlist** opens with Jazz Radar and New Comedy Albums, followed by nine music labels in alphabetical order. Tompkins Square is the folk pick. Select an album or entry count to preview the titles.

**All feeds** shows all 19 choices, including Blue Note by itself and the seven individual comedy sources. The original 17 addresses still work. The directory does not change subscriptions in Manual Play. If you prefer fewer repeats, use Jazz Radar alone for jazz and New Comedy Albums alone for comedy.

## Jazz Radar

https://musicforcarports.github.io/record-label-radar/jazz.xml

The feed includes up to four releases apiece from Blue Note, Impulse!, ECM, Jazz Dispensary and International Anthem. Dated releases and reissues from the last 365 days qualify. Titles are deduplicated and sorted newest first. When available, Blue Note gets two contemporary titles and two Classic Vinyl reissues.

The update checks label catalogs, Bandcamp, the Blue Note and Verve stores, and linked Apple album metadata. It selects records from ECM’s jazz category, skips tagged ambient, drone and classical material, and checks the release dates of new pressings. Genre tags are incomplete, and the feed cannot guarantee how every album sounds. A label can have fewer than four qualifying albums.

## New Comedy Albums

https://musicforcarports.github.io/record-label-radar/comedy.xml

The combined comedy feed now covers the last **180 days**, up to **100 albums**. It retains all seven original comedy sources and adds discovery from Comedy Dynamics, Comedy Records, Goat Song Records, Burn This Records, Rhizome / Helium Comedy, the iTunes comedy chart, and Apple Music catalog searches (including rotating searches for artists). Additional sources appear in the combined feed, not as extra individual stations. Catalog pages and search results may not expose every release.

The update checks release dates, rejects future/expired entries, rejects singles, EPs, podcasts, trailers and video-only catalog announcements when detectable, deduplicates albums, and prioritizes direct Apple Music album links over Bandcamp or store links where an exact match exists. Bandcamp-only albums are retained when a direct Apple album can't be verified. Some genre or release-type metadata may be incomplete and the feed does not promise 100 qualifying albums. Manual Play controls its own import and display behavior.

A small verified seed set is embedded in the updated script so the existing feed starts with more albums even if some sites are briefly unavailable. The seed titles expire naturally, and prior eligible starter albums are merged into the cache without overwriting current records.

## Maintenance

`radar-starter.json` supplies dated album records on the first run. After that, separate caches for jazz and comedy preserve eligible entries through temporary outages. The music and comedy source lists retain their original URLs and can also include older catalog entries. The built-in checks verify that each individual feed contains only its source. Run `python -m unittest discover -s tests` for offline tests or `python update.py` for a live refresh with the existing dependencies installed. The upgrade does not add dependencies. The packaged tests cover the new window, capacity, duplicate handling, Apple metadata validation, and preservation of cached albums during outages. GitHub Pages publishes the public folder. SITE_URL can override the default base address.

## Individual addresses

These individual feeds keep their existing addresses.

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

