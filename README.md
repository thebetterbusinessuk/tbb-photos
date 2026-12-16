# tbb-photos

A small library of freely licensed photos of well-known brands (shops, products, vehicles, headquarters), used in The Better Business's short social videos.

- Every photo comes from Wikimedia Commons under CC0, public domain, CC BY or CC BY-SA. The author, licence and source page for each one are in media/<brand>/credits.json, and videos credit them in their captions.
- brands.json lists the brands and the Commons searches used. Add a brand there and the Action fetches it on its next run (every two hours, or run it by hand from the Actions tab).
- media/index.json shows which brands are done and how many photos each has. Each brand folder has a numbered contact.jpg for picking.
- To refetch a brand, delete its media/<slug>/DONE.

Brand names are trademarks of their owners. This repo is not affiliated with any of them.

## Using it from a video run

    git clone --depth 1 https://github.com/thebetterbusinessuk/tbb-photos
    cat tbb-photos/media/index.json
