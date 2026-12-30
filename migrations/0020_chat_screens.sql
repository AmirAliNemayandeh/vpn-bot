-- Bot messages that the next screen in the same private chat replaces.
CREATE TABLE chat_screens (
  chat_id INTEGER NOT NULL,
  message_id INTEGER NOT NULL,
  PRIMARY KEY (chat_id, message_id)
);
