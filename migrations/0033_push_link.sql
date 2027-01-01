-- Where a tap on the latest notice should lead.
ALTER TABLE push_notes ADD COLUMN url TEXT NOT NULL DEFAULT '/panel';
