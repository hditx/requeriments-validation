FROM node:22-alpine AS build

# Habilitar exclusivamente pnpm vía corepack (sin usar npm)
RUN corepack enable && corepack prepare pnpm@9.12.3 --activate

WORKDIR /app

COPY .npmrc package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile --ignore-scripts

COPY . .
# Reconstruir binario de esbuild permitido, ejecutar toda la suite de pruebas del frontend y compilar bundle Web
RUN pnpm rebuild esbuild && pnpm run test && pnpm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
