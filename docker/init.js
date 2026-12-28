// Runs only on first initialization of the named database volume.
db.getSiblingDB("pulseops").createUser({
  user: "pulseops_app",
  pwd: process.env.APP_DB_PASSWORD,
  roles: [{ role: "readWrite", db: "pulseops" }]
})
