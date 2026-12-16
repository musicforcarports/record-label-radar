# Record Label Radar

[Choose a feed](https://musicforcarports.github.io/record-label-radar/) · [Jazz Radar](https://musicforcarports.github.io/record-label-radar/jazz.xml) · [New Comedy Albums](https://musicforcarports.github.io/record-label-radar/comedy.xml) · [Workflow runs](https://github.com/musicforcarports/record-label-radar/actions)

## Update the existing GitHub repository

1. Unzip the download and open [Upload files on main](https://github.com/musicforcarports/record-label-radar/upload/main).
2. Drag `update.py`, `radar-starter.json`, `README.md` and the `tests` folder onto the upload page together. Check that `update.py` is at the top level and the test appears as `tests/test_update.py`. Leave all other files in the repository in place. No hidden files are needed.
3. Choose **Commit changes** on `main`. The existing workflow will run and then refresh the feeds every six hours. Check the [Actions tab](https://github.com/musicforcarports/record-label-radar/actions) for successful update and deploy jobs.
4. Open the [feed directory](https://musicforcarports.github.io/record-label-radar/). Press **Copy RSS** beside a station and paste its address into Manual Play. Repeat for each station you want. If the browser blocks clipboard access, copy the selected text manually.

## Choose your stations

**Shortlist** opens with Jazz Radar and New Comedy Albums, followed by nine music labels in alphabetical order. Tompkins Square is the folk pick. Select an album or entry count to preview the titles.

**All feeds** shows all 19 choices, including Blue Note by itself and the seven individual comedy sources. The original 17 addresses still work. The directory does not change subscriptions in Manual Play. If you prefer fewer repeats, use Jazz Radar alone for jazz and New Comedy Albums alone for comedy.

## Jazz Radar

https://musicforcarports.github.io/record-label-radar/jazz.xml

The feed includes up to four releases apiece from Blue Note, Impulse!, ECM, Jazz Dispensary and International Anthem. Dated releases and reissues from the last 365 days qualify. Titles are deduplicated and sorted newest first. When available, Blue Note gets two contemporary titles and two Classic Vinyl reissues.

The update checks label catalogs, Bandcamp, the Blue Note and Verve stores, and linked Apple album metadata. It selects records from ECM’s jazz category, skips tagged ambient, drone and classical material, and checks the release dates of new pressings. Genre tags are incomplete, and the feed cannot guarantee how every album sounds. A label can have fewer than four qualifying albums.

## New Comedy Albums

https://musicforcarports.github.io/record-label-radar/comedy.xml

The comedy feed covers the last 90 days, up to 40 titles. It uses label audio listings, Bandcamp, store release dates and Apple album metadata. It skips undated material and excludes announcements without audio album evidence.

## Maintenance

`radar-starter.json` supplies dated album records on the first run. After that, separate caches for jazz and comedy preserve eligible entries through temporary outages. The music and comedy source lists retain their original URLs and can also include older catalog entries. The built-in checks verify that each individual feed contains only its source. Run `python -m unittest discover -s tests` for offline tests or `python update.py` for a live refresh with the existing dependencies installed. GitHub Pages publishes the public folder. SITE_URL can override the default base address.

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

