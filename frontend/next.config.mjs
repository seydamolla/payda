import path from "node:path";
import { fileURLToPath } from "node:url";

const dev = process.env.NODE_ENV === "development";
export default {
  ...(dev
    ? {
        async rewrites() {
          return [
            {
              source: "/api/:path*",
              destination: "http://127.0.0.1:8231/api/:path*",
            },
          ];
        },
      }
    : { output: "export" }),
  turbopack: { root: path.dirname(fileURLToPath(import.meta.url)) },
  devIndicators: false,
  images: { unoptimized: true },
};
