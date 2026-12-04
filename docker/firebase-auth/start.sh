#!/bin/sh
# Gli account vengono salvati nel volume quando il container si ferma
# e ricaricati al riavvio.
set -e
set -- emulators:start --only auth --project demo-aichain-crm --export-on-exit /data/export
if [ -f /data/export/firebase-export-metadata.json ]; then
  set -- "$@" --import /data/export
fi
exec node node_modules/firebase-tools/lib/bin/firebase.js "$@"
