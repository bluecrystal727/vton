/** @type {import('next').NextConfig} */
const config = {
  poweredByHeader: false,
  images: { unoptimized: true },
  async rewrites() {
    const localApi = process.env.LOCAL_API_URL;
    return localApi ? [{ source: "/api/:path*", destination: localApi + "/api/:path*" }] : [];
  },
};

module.exports = config;
