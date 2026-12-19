import { defineConfig } from "wxt";

export default defineConfig({
  manifestVersion: 3,
  manifest: ({ browser }) => ({
    name: "micro pen",
    description: "Private, local-first form filling.",
    permissions: [
      "storage",
      "tabs",
      "activeTab",
      "scripting",
      ...(browser === "chrome" ? ["sidePanel"] : []),
    ],
    host_permissions: ["http://*/*", "https://*/*"],
    action: { default_title: "micro pen" },
    ...(browser === "firefox"
      ? {
          sidebar_action: {
            default_panel: "panel.html",
            default_title: "micro pen",
          },
          browser_specific_settings: {
            gecko: {
              id: "micro-pen@local",
              strict_min_version: "140.0",
              data_collection_permissions: { required: ["none"] },
            },
          },
        }
      : {
          side_panel: { default_path: "panel.html" },
        }),
  }),
});
