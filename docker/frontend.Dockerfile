# The web app: plain files, and Nginx, which also hands /api on to the API.
#
#   docker build --file docker/frontend.Dockerfile .

FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS build
WORKDIR /app
COPY package.json package-lock.json ./
COPY contracts/package.json contracts/
COPY frontend/package.json frontend/
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend frontend
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6
# At its start, Nginx fills these into the template and writes the result to conf.d.
ENV STUDIO_API=api:8000 STUDIO_STORAGE_ORIGIN="" STUDIO_HOSTS="~." NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY docker/studio.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/frontend/dist /usr/share/nginx/html
# By number, because Kubernetes can't see that a name isn't root.
USER 101
EXPOSE 8080
