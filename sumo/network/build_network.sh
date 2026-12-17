#!/bin/bash
# OSM verisinden SUMO agi uretir (OSM verisi: © OpenStreetMap contributors)
cd "$(dirname "$0")"
netconvert --osm-files map.osm -o net.net.xml \
  --geometry.remove --roundabouts.guess --ramps.guess \
  --junctions.join --tls.guess-signals \
  --keep-edges.by-vclass passenger
