-- PostgreSQL schema for ISSSF, generated from app.models. No real student data.


CREATE TABLE roles (
	id SERIAL NOT NULL, 
	code VARCHAR(20) NOT NULL, 
	label VARCHAR(100) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_role CHECK (code IN ('student','staff','admin')), 
	UNIQUE (code)
)

;


CREATE TABLE sources (
	title VARCHAR(250) NOT NULL, 
	url VARCHAR(2048) NOT NULL, 
	checked_at TIMESTAMP WITH TIME ZONE, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (url)
)

;


CREATE TABLE departments (
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(250) NOT NULL, 
	source_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE materials (
	title VARCHAR(250) NOT NULL, 
	category VARCHAR(20) NOT NULL, 
	body TEXT NOT NULL, 
	source_id INTEGER NOT NULL, 
	visibility VARCHAR(20) DEFAULT 'all' NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_material_category CHECK (category IN ('reference','history')), 
	CONSTRAINT ck_visibility CHECK (visibility IN ('all','staff')), 
	CONSTRAINT uq_material UNIQUE (source_id, title), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE rooms (
	building VARCHAR(100) NOT NULL, 
	number VARCHAR(30) NOT NULL, 
	capacity INTEGER, 
	source_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_room UNIQUE (building, number), 
	CONSTRAINT ck_room_capacity CHECK (capacity IS NULL OR capacity > 0), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE study_groups (
	name VARCHAR(40) NOT NULL, 
	source_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE subjects (
	name VARCHAR(250) NOT NULL, 
	source_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE users (
	id SERIAL NOT NULL, 
	login VARCHAR(80) NOT NULL, 
	full_name VARCHAR(200) NOT NULL, 
	password_hash VARCHAR(256) NOT NULL, 
	role_id INTEGER NOT NULL, 
	blocked BOOLEAN DEFAULT false NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (login), 
	FOREIGN KEY(role_id) REFERENCES roles (id)
)

;


CREATE TABLE agent_requests (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	question TEXT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	answer TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_agent_status CHECK (status IN ('answered','clarify','insufficient','unavailable','conflict')), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE audit_events (
	id SERIAL NOT NULL, 
	actor_id INTEGER, 
	event VARCHAR(40) NOT NULL, 
	entity VARCHAR(24) NOT NULL, 
	record_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	details VARCHAR(500), 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
)

;


CREATE TABLE record_versions (
	id SERIAL NOT NULL, 
	entity VARCHAR(24) NOT NULL, 
	record_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	data_json JSON NOT NULL, 
	actor_id INTEGER NOT NULL, 
	changed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_record_version UNIQUE (entity, record_id, version), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
)

;


CREATE TABLE sessions (
	token_hash VARCHAR(64) NOT NULL, 
	user_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (token_hash), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE INDEX ix_sessions_user_id ON sessions (user_id);


CREATE TABLE teachers (
	full_name VARCHAR(200) NOT NULL, 
	position VARCHAR(150), 
	department_id INTEGER NOT NULL, 
	source_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(department_id) REFERENCES departments (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE user_scopes (
	user_id INTEGER NOT NULL, 
	category VARCHAR(24) NOT NULL, 
	PRIMARY KEY (user_id, category), 
	CONSTRAINT ck_scope CHECK (category IN ('sources','departments','teachers','rooms','study_groups','subjects','schedule_entries','materials')), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE agent_citations (
	request_id INTEGER NOT NULL, 
	ordinal INTEGER NOT NULL, 
	entity VARCHAR(24) NOT NULL, 
	record_id INTEGER NOT NULL, 
	record_version INTEGER NOT NULL, 
	source_id INTEGER NOT NULL, 
	excerpt TEXT NOT NULL, 
	PRIMARY KEY (request_id, ordinal), 
	FOREIGN KEY(request_id) REFERENCES agent_requests (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;


CREATE TABLE schedule_entries (
	group_id INTEGER NOT NULL, 
	subject_id INTEGER NOT NULL, 
	teacher_id INTEGER NOT NULL, 
	room_id INTEGER NOT NULL, 
	starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	source_id INTEGER NOT NULL, 
	id SERIAL NOT NULL, 
	version INTEGER DEFAULT '1' NOT NULL, 
	published BOOLEAN DEFAULT false NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_lesson_time CHECK (ends_at > starts_at), 
	CONSTRAINT uq_lesson UNIQUE (group_id, subject_id, teacher_id, room_id, starts_at), 
	FOREIGN KEY(group_id) REFERENCES study_groups (id), 
	FOREIGN KEY(subject_id) REFERENCES subjects (id), 
	FOREIGN KEY(teacher_id) REFERENCES teachers (id), 
	FOREIGN KEY(room_id) REFERENCES rooms (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)

;

CREATE INDEX ix_lesson_group_time ON schedule_entries (group_id, starts_at);

CREATE INDEX ix_material_search ON materials USING GIN (to_tsvector('russian', title || ' ' || body));
