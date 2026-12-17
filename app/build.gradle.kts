plugins {
    id("com.android.application")
}

android {
    namespace = "com.djbellanger.fieldstation"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.djbellanger.fieldstation"
        minSdk = 26
        targetSdk = 35
        // versionName is the real version: bump it when you release (see CHANGELOG.md).
        // versionCode keeps counting up with every CI build so each build installs over the last.
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.2.0"
    }

    val ks = rootProject.file("signing/fieldstation.jks")
    signingConfigs {
        create("fieldstation") {
            storeFile = ks
            storePassword = "fieldstation"
            keyAlias = "fieldstation"
            keyPassword = "fieldstation"
        }
    }

    buildTypes {
        getByName("debug") {
            if (ks.exists()) signingConfig = signingConfigs.getByName("fieldstation")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    // Wear OS Data Layer: notes from the watch (#38). The phone app's first library.
    implementation("com.google.android.gms:play-services-wearable:19.0.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")   // real org.json for unit tests (Android's is a stub there)
}

