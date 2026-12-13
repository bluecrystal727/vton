import type { AppProps } from "next/app";
import Head from "next/head";
import "../styles/globals.css";

export default function App({ Component, pageProps }: AppProps) {
  return <>
    <Head>
      <title>Fitting Room</title>
      <meta name="description" content="Manage stores, products, and virtual try-ons on your local network." />
    </Head>
    <Component {...pageProps} />
  </>;
}
