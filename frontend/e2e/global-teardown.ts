import { reseed } from "./reseed";

export default async function globalTeardown() {
  reseed("teardown");
}
