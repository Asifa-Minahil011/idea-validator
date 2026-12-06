import { db } from "../db";
import { Profile } from "../types";

export const usersRepo = {
  async create(email: string, hash: string) {
    const r = await db().query("INSERT INTO users(email, hash) VALUES ($1,$2) RETURNING id, email", [email, hash]);
    await db().query("INSERT INTO profiles(user_id) VALUES ($1)", [r.rows[0].id]);
    return r.rows[0] as { id: string; email: string };
  },
  async byEmail(email: string) {
    const r = await db().query("SELECT id, email, hash FROM users WHERE email=$1", [email]);
    return r.rows[0] as { id: string; email: string; hash: string } | undefined;
  },
};

export const profilesRepo = {
  async get(userId: string): Promise<Profile | undefined> {
    const r = await db().query("SELECT * FROM profiles WHERE user_id=$1", [userId]);
    return r.rows[0];
  },
  async update(userId: string, p: Omit<Profile, "user_id" | "version">): Promise<Profile> {
    const r = await db().query(
      `UPDATE profiles SET skills=$2, hours_per_week=$3, weeks_available=$4, team_size=$5, compute=$6,
         goal=$7, interests=$8, version=version+1, updated_at=now() WHERE user_id=$1 RETURNING *`,
      [userId, p.skills, p.hours_per_week, p.weeks_available, p.team_size, p.compute, p.goal, p.interests],
    );
    return r.rows[0];
  },
};
