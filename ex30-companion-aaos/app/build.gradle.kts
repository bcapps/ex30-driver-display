import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
}

// keystore.properties is not committed (see .gitignore) and is only needed
// for the maintainer's Play uploads. Play App Signing flow: the AAB is
// uploaded signed with this key, Google holds the actual signing key.
// Without the file, release builds are simply unsigned (debug is unaffected).
val keystorePropsFile = rootProject.file("keystore.properties")
val internalChecks = providers.gradleProperty("mediaCheck").orNull == "true"
val keystoreProps = Properties().apply {
    if (keystorePropsFile.exists()) FileInputStream(keystorePropsFile).use { load(it) }
}

android {
    namespace = "com.ex30companion"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.bcapps.ex30display"
        minSdk = 32
        targetSdk = 35
        versionCode = 15
        versionName = "0.1.14"
    }

    signingConfigs {
        create("release") {
            if (keystorePropsFile.exists()) {
                storeFile = rootProject.file(keystoreProps.getProperty("storeFile"))
                storePassword = keystoreProps.getProperty("storePassword")
                keyAlias = keystoreProps.getProperty("keyAlias")
                keyPassword = keystoreProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        getByName("debug") {
            buildConfigField("boolean", "CHECKS", "true")
        }
        getByName("release") {
            buildConfigField("boolean", "CHECKS", internalChecks.toString())
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
            // Only attach the signing config when the keystore is actually
            // present, so debug builds and CI without the keystore still work.
            if (keystorePropsFile.exists()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    buildFeatures {
        viewBinding = true
        buildConfig = true
    }

    // Parked checks and the notification listener are opt-in for internal Play builds.
    sourceSets {
        getByName("debug").setRoot("src/mediaCheck")
        if (internalChecks) {
            getByName("release").setRoot("src/mediaCheck")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    useLibrary("android.car")
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")
    implementation("androidx.activity:activity-ktx:1.9.2")
    implementation("com.google.zxing:core:3.6.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")

    // Car App Library for the Automotive host's display status screen.
    implementation("androidx.car.app:app:1.7.0")
    implementation("androidx.car.app:app-automotive:1.7.0")
}

// Phase 2 read-only invariant: fail the build if any vehicle-property write
// API appears in app sources. Enforced before every build, not opt-in.
tasks.register("verifyReadOnly") {
    group = "verification"
    description = "Fails build if a vehicle-property write API is referenced in app sources."
    val srcDir = file("src")
    inputs.dir(srcDir)
    doLast {
        val banned = listOf(
            "setProperty(",
            "CarPropertyManager.set",
            ".setBooleanProperty(",
            ".setIntProperty(",
            ".setFloatProperty("
        )
        val offenders = mutableListOf<String>()
        srcDir.walkTopDown()
            .filter { it.isFile && (it.extension == "kt" || it.extension == "java") }
            .forEach { f ->
                f.readLines().forEachIndexed { i, line ->
                    if (banned.any { it in line }) {
                        offenders += "${f.relativeTo(projectDir)}:${i + 1}: ${line.trim()}"
                    }
                }
            }
        if (offenders.isNotEmpty()) {
            throw GradleException(
                "Read-only invariant violated — this app must never write vehicle properties:\n" +
                    offenders.joinToString("\n")
            )
        }
    }
}

tasks.named("preBuild").configure { dependsOn("verifyReadOnly") }
