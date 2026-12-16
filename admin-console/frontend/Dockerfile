# Build stage: compile Vue3 admin UI (base=/admin/ from vite.config.ts)
FROM node:20-alpine AS build
WORKDIR /ui
COPY admin-console/frontend/package*.json ./
# 国内镜像源加速（服务器构建时 npm 官方源较慢）
RUN npm install --no-audit --no-fund --registry=https://registry.npmmirror.com
COPY admin-console/frontend/ ./
RUN npm run build

# Serve stage: static files under /usr/share/nginx/html/admin
FROM nginx:alpine
COPY --from=build /ui/dist /usr/share/nginx/html/admin
COPY deploy/admin-nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
