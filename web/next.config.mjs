/** Static export, deployable on Vercel with cleanUrls (see vercel.json). */
const nextConfig = {
  output: "export",
  images: { unoptimized: true },
  reactStrictMode: true,
};

export default nextConfig;
