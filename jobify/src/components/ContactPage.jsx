import React from "react";
import Contact from "./Contact.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";

/** /contact: the contact details and form as a standalone page (the same component the home page embeds). */
export default function ContactPage() {
  usePageTitle("/contact");
  return (
    <main id="main-content">
      <Contact page />
    </main>
  );
}
