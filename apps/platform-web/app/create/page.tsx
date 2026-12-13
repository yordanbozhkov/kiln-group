import { redirect } from "next/navigation";

// New game replaced the single-page create form (starter pack step 3). Old links and bookmarks land on its start.
export default function CreatePage() {
  redirect("/new");
}
