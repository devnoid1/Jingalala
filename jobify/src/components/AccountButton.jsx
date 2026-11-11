import React from "react";
import { UserButton } from "@clerk/react";

/** Clerk's account menu, in its own chunk so the marketing page only pays for it when a signed-in user is present. */
export default function AccountButton() {
  return <UserButton />;
}
