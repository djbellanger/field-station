plugins {
    id("com.android.application")
}

// Field Station on the watch (#38). Same applicationId and same signing key as the phone app:
// the Wear OS Data Layer only connects two apps that match on both, and silently delivers nothing otherwise.
android {
    namespace = "com.djbellanger.fieldstation.watch"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.djbellanger.fieldstation"
        minSdk = 30
        targetSdk = 35
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "0.3.0"   // a watch-v* release per main build that changes wear/ (see build.yml)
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
    implementation("com.google.android.gms:play-services-wearable:19.0.0")
    testImplementation("junit:junit:4.13.2")
}
