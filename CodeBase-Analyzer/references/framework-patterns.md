# 框架探索模式

只載入與目前程式庫相符的章節。以下內容只是搜尋線索，每個結果都必須回到原始碼確認。

## Java 與 Spring Boot

- 套件與建置清單：`pom.xml`、`build.gradle`、`build.gradle.kts`、多模組設定。
- 進入點：`@SpringBootApplication`、`SpringApplication.run`、`CommandLineRunner`。
- HTTP：`@RequestMapping`、`@GetMapping`、`@PostMapping`、`@PutMapping`、`@PatchMapping`、`@DeleteMapping`、Functional Route。
- 邊界：Controller、Service、Repository、Configuration、Filter、Interceptor、Aspect。
- 資料：JPA Entity 與 Repository、JDBC Template、MyBatis Mapper、Liquibase／Flyway Migration。
- 非同步：`@KafkaListener`、`@RabbitListener`、`@JmsListener`、`@Scheduled`、Application Event。
- 組裝方式：Constructor Injection、`@Bean`、Qualifier、Profile、Conditional Bean。

## JavaScript 與 TypeScript

- 套件與建置清單：`package.json`、Lockfile、Workspace 檔案、`tsconfig*.json`、Bundler 設定。
- 進入點：Package Script、`main`、`exports`、Server Bootstrap、框架特定的 App Root。
- HTTP／Server：Express、Fastify、Nest、Next 的 Route Registration、Middleware、Controller、Server Action。
- React：Router 定義、Page／Route、Component、Hook、Context、State Store、API Client。
- Vue：Router 定義、View、Component、Composable、Pinia／Vuex Store、API Client。
- 資料與非同步：ORM Schema、Migration、Queue Consumer／Producer、Cron 或 Worker 設定。
- 動態關係：Dependency Injection Container、Decorator、自動載入模組、Filesystem Routing。

## Python

- 套件與建置清單：`pyproject.toml`、`requirements*.txt`、`Pipfile`、`setup.py`、`manage.py`。
- 進入點：Console Script、`__main__.py`、ASGI／WSGI App、Worker 與 Scheduler 啟動程式。
- HTTP：FastAPI Decorator 與 Router、Flask Blueprint／Route、Django URL 設定與 View。
- 邊界：Service Module、Domain Package、Repository／Data Access、Dependency Provider、Middleware。
- 資料：SQLAlchemy／Django Model、Alembic／Django Migration、Serializer 與 Schema。
- 非同步：Celery Task、Queue Consumer、Signal、Scheduled Job。
- 動態關係：字串形式 Import、Plugin Registry、Decorator、框架自動探索。

## 跨領域的程式庫證據

- Container 與部署：`Dockerfile*`、Compose、Helm、Kubernetes、Terraform、CI Workflow。
- 契約：OpenAPI、GraphQL Schema、Protocol Buffers、AsyncAPI、JSON Schema。
- 儲存：Migration 目錄、ORM Schema、SQL、Cache Client、Blob／File Adapter。
- 外部整合：HTTP Client、SDK 初始化、Message Broker、Email／SMS／Payment Provider。
- 安全性：Authentication Middleware、Authorization Annotation／Guard、Secret Reference、CORS／CSRF。
