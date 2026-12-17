import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // better-sqlite3 is a native module; keep it external to the server bundle.
  serverExternalPackages: ["better-sqlite3"],
  experimental: {
    // The SQLite file is large-ish; allow the server to read it directly.
    serverActions: {
      bodySizeLimit: "2mb",
    },
  },
};

export default nextConfig;
