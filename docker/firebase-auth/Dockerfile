# Emulatore Firebase Auth: SOLO per il login locale (ADR-004), mai in produzione.
# Accetta token non firmati e salva le password in chiaro.
FROM node:20-alpine

WORKDIR /emulator
COPY package.json package-lock.json ./
# Versioni e hash fissati dal lockfile; nessuno script di installazione
RUN npm ci --omit=optional --ignore-scripts --no-audit --no-fund
COPY firebase.json start.sh ./
# Su Windows Git può convertire gli a capo in CRLF: sh non li accetta
RUN sed -i 's/\r$//' start.sh && mkdir /data && chown node:node /data /emulator

USER node
EXPOSE 9099
CMD ["sh", "start.sh"]
