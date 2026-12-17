"use client";

import { useMemo } from "react";
import { createTheme, ThemeProvider } from "@mui/material/styles";

export function MuiProvider({ children }: { children: React.ReactNode }) {
  const theme = useMemo(() => createTheme({
    palette: {
      mode: "light",
      primary: { main: "#213a51", contrastText: "#fbf8f0" },
      secondary: { main: "#436a83", contrastText: "#ffffff" },
      success: { main: "#3f6f57" },
      warning: { main: "#8e6420" },
      error: { main: "#a9402b" },
      background: { default: "#f3eee2", paper: "#fbf8f0" },
      divider: "#d9d0bc",
      text: { primary: "#1a1c22", secondary: "#545b63" },
    },
    shape: { borderRadius: 12 },
    typography: {
      fontFamily: "var(--font-inter), var(--font-deva), ui-sans-serif, system-ui, sans-serif",
      button: { textTransform: "none", fontWeight: 600 },
    },
    components: {
      MuiButton: {
        styleOverrides: {
          root: { minWidth: 0, borderRadius: 999, boxShadow: "none" },
          contained: { boxShadow: "0 1px 2px rgba(26, 28, 34, .12)" },
        },
      },
      MuiPaper: {
        styleOverrides: {
          root: { backgroundImage: "none" },
          outlined: { borderColor: "#d9d0bc" },
        },
      },
    },
  }), []);

  return <ThemeProvider theme={theme}>{children}</ThemeProvider>;
}
