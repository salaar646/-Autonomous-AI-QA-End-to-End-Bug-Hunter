FROM node:22-bookworm-slim
WORKDIR /srv
COPY package*.json ./
RUN --mount=type=secret,id=trust if [ -f /run/secrets/trust ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/trust; fi; npm ci
COPY --chown=node:node . .
ENV API_ORIGIN=http://api:8100 NEXT_TELEMETRY_DISABLED=1
RUN npm run build
USER node
CMD ["npm","start"]
