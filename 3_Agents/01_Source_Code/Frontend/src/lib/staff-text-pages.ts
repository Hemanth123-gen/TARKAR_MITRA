// Staff page texts, [Marathi, Hindi] by English text. Split in two files so each part of the screens has its own list.
import DASH from "@/lib/staff-text-dash";
import EXT from "@/lib/staff-text-ext";
import MORE from "@/lib/staff-text-more";

const PAGES: Record<string, [string, string]> = { ...DASH, ...MORE, ...EXT };
export default PAGES;
