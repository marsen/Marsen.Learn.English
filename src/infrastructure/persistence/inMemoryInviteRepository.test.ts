import { InMemoryInviteRepository } from "./inMemoryInviteRepository";
import { inviteRepositoryCases } from "./inviteRepository.cases";

inviteRepositoryCases("記憶體版", async () => {
  const repo = new InMemoryInviteRepository();
  let n = 0;
  return {
    repo,
    addAccount: async () => `account-${(n += 1)}`,
    revoke: async (code) => repo.revoke(code, new Date()),
  };
});
