import type { GetServerSideProps } from "next";
import Console from "../components/console";

const routes = new Set([
  "", "login", "admin/dashboard", "admin/products", "admin/stores", "admin/history",
  "review", "store/products", "store/history",
]);

export const getServerSideProps: GetServerSideProps = async ({ params, res }) => {
  const route = params?.screen;
  const pathname = Array.isArray(route) ? route.join("/") : route ?? "";
  if (!routes.has(pathname)) return { notFound: true };

  res.setHeader("Cache-Control", "private, no-store");
  return { props: {} };
};

export default Console;
