# Build React frontend
FROM node:22-alpine AS build

WORKDIR /app

COPY Frontend/package*.json ./

RUN npm ci

COPY Frontend/ ./

RUN npm run build

# Serve frontend using Nginx
FROM nginx:alpine

COPY --from=build /app/dist /usr/share/nginx/html

COPY Frontend/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]