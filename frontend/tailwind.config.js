import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('tailwindcss').Config} */
export default {
  content: [path.join(here, "index.html"), path.join(here, "src/**/*.{ts,tsx}")],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#2b0b40", 900: "#3c1053", 800: "#4a1a66", 700: "#5a287d", 600: "#6d3a93", 500: "#8556a8" },
        teal: { 50: "#f7f2fb", 100: "#efe4f6", 200: "#dfc9ed", 300: "#c9a6e0", 400: "#a97ccc", 500: "#8650b5", 600: "#5a287d", 700: "#4a1a66", 800: "#3c1053" },
      },
      fontFamily: { sans: ["\"Segoe UI\"", "-apple-system", "BlinkMacSystemFont", "Roboto", "\"Helvetica Neue\"", "Arial", "sans-serif"] },
      borderRadius: { xl: "0.75rem" },
    },
  },
  plugins: [],
};
