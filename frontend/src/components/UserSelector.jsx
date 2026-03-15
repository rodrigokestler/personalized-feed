import { useEffect, useState } from "react";
import client from "../api/client";

export default function UserSelector({ selectedUserId, onSelectUser }) {
  const [users, setUsers] = useState([]);
  const [grouped, setGrouped] = useState({});

  useEffect(() => {
    const fetchUsers = async () => {
      try {
        const res = await client.get("/users");
        const userList = res.data.users || [];
        setUsers(userList);

        // Group by archetype
        const groups = {};
        for (const u of userList) {
          if (!groups[u.archetype]) groups[u.archetype] = [];
          groups[u.archetype].push(u);
        }
        setGrouped(groups);
      } catch (err) {
        console.error("Error loading users:", err);
      }
    };
    fetchUsers();
  }, []);

  const selectedUser = users.find((u) => u.user_id === selectedUserId);

  return (
    <div className="flex items-center gap-4">
      <select
        value={selectedUserId || ""}
        onChange={(e) => onSelectUser(e.target.value || null)}
        className="bg-gray-800 text-white border border-gray-700 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
      >
        <option value="">Seleccionar usuario...</option>
        {Object.entries(grouped).map(([archetype, archUsers]) => (
          <optgroup key={archetype} label={archetype}>
            {archUsers.map((u) => (
              <option key={u.user_id} value={u.user_id}>
                {u.username} ({u.user_id})
              </option>
            ))}
          </optgroup>
        ))}
      </select>

      {selectedUser && (
        <span className="text-xs px-2.5 py-1 rounded-full bg-gray-800 text-gray-300">
          {selectedUser.archetype}
        </span>
      )}
    </div>
  );
}
